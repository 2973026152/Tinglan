"""片段结束时用 CPU 检查。只把可验证的严重损坏交给重试。"""
import json, re, wave
import book as b
from native import RATE, Stopped

def runs(mask):
    import numpy as np
    change=np.flatnonzero(np.diff(np.r_[False,mask,False]))
    return [(int(a),int(z)) for a,z in change.reshape(-1,2)]

def inspect_pcm(pcm,expected):
    import numpy as np
    a=np.frombuffer(pcm,'<i2')
    y=a.astype('f')/32768
    frames=y[:len(y)//240*240].reshape(-1,240)
    power=np.mean(frames**2,axis=1)
    active=np.flatnonzero(power>.004**2)
    issues=[]
    def flag(label,t,hard=False):
        issues.append([label,round(float(t),2),hard])
    if not len(active):
        flag('几乎无声',0,not len(y) or float(np.max(np.abs(y)))<.0006)
        return issues
    if active[0]>160:flag('开头过长',0)
    if len(power)-active[-1]>180:flag('尾部过长',active[-1]/100)
    if len(active)>1:
        gaps=np.diff(active)
        k=gaps.argmax()
        if gaps[k]>160:flag('句中长停顿',active[k]/100)
    if expected>=3 and len(y)/RATE>expected*1.85+1:
        flag('时长异常',0)
    clipped=np.abs(y)>=.9999
    if clipped.any():
        a0,z=max(runs(clipped),key=lambda pair:pair[1]-pair[0])
        if z-a0>=48:flag('连续满幅削波',a0/RATE,True)
        elif clipped.sum()>=24:flag('多处满幅',a0/RATE)
    # 同一段非静音 PCM 逐字节重复，排除正常重复台词或相似语调。
    seen={}
    for k in range(0,len(power)-9,5):
        if power[k:k+10].mean()<.0001:continue
        start=k*480
        key=pcm[start:start+4800]
        prev=seen.setdefault(key,start)
        if start-prev>=4800 and start+19200<=len(pcm) and pcm[prev:prev+19200]==pcm[start:start+19200]:
            flag('波形重复卡顿',start/48000,True)
            break
    # 检查持续的单频强音。仅对稳定超过 0.6 秒的近纯音重试。
    m=len(y)//960
    if m>=15:
        z=y[:m*960].reshape(m,960)
        spec=abs(np.fft.rfft(z*np.hanning(960),axis=1))**2
        peak=spec.argmax(axis=1)
        idx=np.arange(m)
        narrow=sum(spec[idx,(peak+i).clip(0,480)] for i in (-1,0,1))
        pure=(narrow>.97*spec.sum(axis=1))&(peak>=16)&(np.mean(z*z,axis=1)>.001)
        for k,end in runs(pure):
            if end-k>=15 and np.ptp(peak[k:end])<=1:
                flag('持续窄带强音',k*.04,True)
                break
    return issues

def spans(job):
    for i,p in enumerate(job['parts']):
        off=0
        for a,z,n in p.get('clips',[]):
            if off:off+=round(b.gap(job['text'],a)*RATE)
            yield i,p,a,z,n,off
            off+=n
        if off and off!=p['frames']:raise ValueError('片段索引和录音长度不一致，请检查第 %d 段'%(i+1))

def stamp(t):
    ms=round(t*100)
    return f'{ms//6000:02d}:{ms//100%60:02d}.{ms%100:02d}'

def report(folder,job,stop,note,force=False):
    import retake
    rows=[]
    scanned=0
    last=None
    text=job['text']
    for i,p,a,z,n,off in spans(job):
        if stop():raise Stopped()
        if last!=i:
            last=i
            good=b.ready(folder,p)
            if force:note(f'正在检查第 {i+1} 段…',i,0)
        if not good or not b.spoken_text(text[a:z]):continue
        scanned+=1
        info=p.get('clip_meta',{}).get(str(a),{})
        issues=info.get('issues')
        drops=info.get('drops',[])
        if force or issues is None:
            with wave.open(str(folder/p['file']),'rb') as w:
                w.setpos(off)
                pcm=w.readframes(n)
            if len(pcm)!=2*n:raise ValueError('片段录音不完整')
            issues=inspect_pcm(pcm,b.estimate(text[a:z],job['lang']))
            if job['lang']=='中文' and 'drops' not in info:drops=retake.tail_drops(pcm)
        def add(rank,label,t):
            rows.append(dict(rank=rank,label=label,part=i,lo=a,hi=z,time=round(off/RATE+t,3)))
        for label,t,hard in issues:add(0 if hard else 1,label,t)
        if info.get('recovered'):add(1,'已重试 · '+info['recovered'][:25],0)
        for t in drops:add(2,'句尾音高突降',t)
    rows.sort(key=lambda r:(r['rank'],r['part'],r['time']))
    result=dict(revision=job['revision'],scanned=scanned,rows=rows)
    lines=[f'已检查 {scanned} 个语音片段，{len(rows)} 处供复听。时间为分段原速位置。音高变化可能是自然语气。']
    for r in rows:
        desc=' '.join(text[r['lo']:r['hi']].split())[:45]
        lines.append(f"第 {r['part']+1} 段  {stamp(r['time'])}  {r['label']}  第 {r['lo']+1} 字  {desc}")
    for name,data in [('复听清单.txt','\n'.join(lines)),('复听清单.json',json.dumps(result,ensure_ascii=False))]:
        tmp=folder/(name+'.tmp')
        tmp.write_text(data,'utf8')
        tmp.replace(folder/name)
    return result

def compact(src,dest,job,stop):
    """原速时间轴不动，仅在导出副本中缩减工作台插入的全零区间。"""
    import numpy as np
    def quiet(w,start,count,reverse):
        length=min(count,round(RATE*.8))//240*240
        if length==0:return 0
        w.setpos(start+count-length if reverse else start)
        y=np.frombuffer(w.readframes(length),'<i2').astype('f').reshape(-1,240)
        voiced=np.flatnonzero(np.mean((y[::-1] if reverse else y)**2,axis=1)>130**2)
        return 240*int(voiced[0]) if len(voiced) else length
    removed=0
    old=0
    spoken=''
    with wave.open(str(src),'rb') as w,wave.open(str(dest),'wb') as out:
        out.setparams(w.getparams())
        pos=prev=0
        for i,p,a,z,n,off in spans(job):
            if stop():raise Stopped()
            current=b.spoken_text(job['text'][a:z])
            if pos:
                gap=round(b.gap(job['text'],a)*RATE)
                w.setpos(pos)
                data=w.readframes(gap)
                if len(data)!=gap*2 or any(data):raise ValueError('停顿位置与原声不符，已保留原文件。')
                ambient=quiet(w,pos-prev,prev,True)+quiet(w,pos+gap,n,False)
                # 保留至少 0.10 秒的换段间隔。空行、章节和符号分隔行保留原停顿。
                protected=(not current or not spoken or
                           re.search(r'\n[^\S\n]*\n',job['text'][old:z]) or
                           len(spoken)<=2 or len(current)<=2)
                keep=gap if protected else min(gap,max(min(2400,gap),gap+4800-ambient))
                removed+=gap-keep
                out.writeframesraw(data[:keep*2])
                pos+=gap
            w.setpos(pos)
            chunk=w.readframes(n)
            if len(chunk)!=2*n:raise ValueError('原速文件不完整')
            out.writeframesraw(chunk)
            pos+=n
            prev=n
            old=a
            spoken=current
        if pos!=w.getnframes():raise ValueError('缺少有效的片段时间索引，无法调整停顿。')
    return removed

