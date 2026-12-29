"""原速片段的音高突降提示与候选重读。分析只做定位，不加工波形。"""
import json, re, uuid, wave
import book as b
from native import RATE

def tail_drops(pcm):
    # 用 8 kHz 的临时副本估计周期。每次只算约两秒，不在实时回调内运算。
    import numpy as np
    raw=np.frombuffer(pcm,'<i2')
    if len(raw)<RATE*.36:return []
    x=raw[:len(raw)//3*3].reshape(-1,3).mean(axis=1,dtype=np.float32)/32768
    frames=np.lib.stride_tricks.sliding_window_view(x,480)[::80]
    win=np.hanning(480).astype(np.float32)
    rms=np.mean(frames**2,axis=1)
    f0=np.zeros(len(frames))
    for i in range(0,len(frames),200):
        keep=np.flatnonzero(rms[i:i+200]>.00016)+i
        if not len(keep):continue
        y=frames[keep]
        power=np.abs(np.fft.rfft((y-y.mean(axis=1,keepdims=True))*win,1024))**2
        ac=np.fft.irfft(power)[:,:95]
        lag=18+ac[:,18:].argmax(axis=1)
        conf=ac[np.arange(len(keep)),lag]/np.maximum(ac[:,0],1e-10)
        f0[keep]=np.where(conf>.60,8000/lag,0)
    # 只提示中高音人声里连续几帧的突降，且其后有实际停顿。自然低音不作判断。
    voiced=f0[f0>0]
    if len(voiced)<16 or np.median(voiced)<225:return []
    low=(f0>0)&(f0<185)
    hits=[]
    for k in np.flatnonzero(low & ~np.r_[False,low[:-1]]):
        if k<10 or low[k:k+3].sum()!=3:continue
        prev=f0[k-14:k] if k>=14 else f0[:k]
        prev=prev[prev>0]
        if len(prev)<4:continue
        before=np.median(prev)
        after=np.median(f0[k:k+3])
        if before<220 or after>before*.70:continue
        if np.count_nonzero(rms[k+3:k+22]<.00004)<3:continue
        t=round(float(k)*.01+.04,2)
        if not hits or t-hits[-1]>.4:hits.append(t)
    return hits

def locate(part,point,text):
    offset=0
    for lo,hi,n in part.get('clips',[]):
        if offset:offset+=round(b.gap(text,lo)*RATE)
        if lo<=point<hi:return lo,hi,offset,n
        offset+=n
    raise ValueError('未找到对应语音片段，请重新打开任务。')

def identity(job,part,lo,hi):
    return dict(revision=job['revision'],file=part['file'],lo=lo,hi=hi,
                text=job['text'][lo:hi],mode=job.get('mode','icl'),
                source=job.get('source_hash',job.get('icl')),adapt=job.get('adapt_hash'))

def propose(folder,job,part,point,engine,stream,note,stop):
    lo,hi,offset,n=locate(part,point,job['text'])
    line=b.spoken_text(job['text'][lo:hi])
    expected=b.estimate(line,job['lang'])
    if not line:raise ValueError('纯停顿片段无需重读。')
    with wave.open(str(folder/part['file']),'rb') as w:
        w.setpos(offset)
        old=w.readframes(n)
    if len(old)!=2*n:raise ValueError('原片段不完整，无法生成对照。')
    stream.mark(lo,hi,job['text'])
    def tick(s):
        note(f'正在试读第 {lo+1}–{hi} 字，原片段未改变…',job['parts'].index(part),min(.99,s/expected))
    pcm=engine.render(line,expected,tick,stop,stream.push)
    dest=folder/'重读试听'/uuid.uuid4().hex
    dest.mkdir(parents=True)
    b.write_pcm(dest/'A.wav',[old],stop)
    b.write_pcm(dest/'B.wav',[pcm],stop)
    info=dict(sampling=engine.sampling,edges=engine.last_edges)
    if job['lang']=='中文':
        info['drops']=tail_drops(pcm)
    rec=dict(target=identity(job,part,lo,hi),meta=info,
             prior=tail_drops(old) if job['lang']=='中文' else [],
             before=b.fingerprint(dest/'A.wav'),after=b.fingerprint(dest/'B.wav'))
    (dest/'info.json').write_text(json.dumps(rec,ensure_ascii=False),'utf8')
    return dest

def checked(folder,job,part,point,token):
    if not re.fullmatch('[a-f0-9]{32}',token):raise ValueError('无效的重读记录。')
    dest=folder/'重读试听'/token
    rec=json.loads((dest/'info.json').read_text('utf8'))
    lo,hi,offset,n=locate(part,point,job['text'])
    path=dest/'B.wav'
    if (rec['target']!=identity(job,part,lo,hi) or not b.frames(path) or
        b.fingerprint(path)!=rec['after'] or b.fingerprint(dest/'A.wav')!=rec['before']):
        raise ValueError('任务或试听文件已变化，请重新试读。')
    with wave.open(str(folder/part['file']),'rb') as src,wave.open(str(dest/'A.wav'),'rb') as ref:
        src.setpos(offset)
        if src.readframes(n)!=ref.readframes(n) or ref.getnframes()!=n:
            raise ValueError('原片段已更新，请重新试读。')
    return path,rec['meta']

