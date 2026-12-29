"""按原文顺序生成。原声、调速缓存与发布版本分开。"""
import sys,time,json,traceback,uuid,wave,subprocess,os
from pathlib import Path
from scriptbook import *
import native as n,checks,quality
from voiceset import Session,exclusive,duration_text
from monitor import Writer
R=n.RATE

def groups(j,units=None):
    if units is None:
        validate(j)
        units=j['units']
    result=[]
    text=j['text']
    for i,u in enumerate(units):
        if u['skip']:continue
        if u['review'] or u['role']=='unknown':raise ValueError(f'第 {i+1} 行仍待确认，请先指派并确认。')
        role=actor(u,j)
        lang=role['lang']
        for a,z in b.phrases(text,u['a'],u['b'],lang):
            if not text[a:z].strip():continue
            prev=result[-1] if result else None
            merge=(prev and prev['z']==a and u['role']==prev['role'] and u['emotion']==prev['emotion']
                   and u['kind'] not in ('chapter','heading','break') and prev['kind'] not in ('chapter','heading','break')
                   and '\n' not in text[prev['a']:z].rstrip() and b.estimate(text[prev['a']:z],lang)<=22
                   and not u.get('boundary') and not prev['boundary'])
            if merge:
                prev['z']=z
                prev['ids'].append(u['id'])
            else:result.append(dict(a=a,z=z,ids=[u['id']],kind=u['kind'],role=u['role'],emotion=u['emotion'],boundary=u.get('boundary',False)))
    if not result:raise ValueError('没有可生成的正文。')
    return result

def speech(j,g):
    from manuscript import pronounce
    return b.spoken_text(pronounce(j['text'][g['a']:g['z']],j.get('pronunciations')))

def fmt(n,k):
    tick=(n*k+R//2)//R
    s,m=divmod(tick,k)
    return f'{s//3600:02}:{s//60%60:02}:{s%60:02},{m:03}' if k==1000 else f'[{s//60:02}:{s%60:02}.{m:02}]'

def encode(src,mp3,stop):
    exe=next((b.HOME/'runtime/ffmpeg/imageio_ffmpeg/binaries').glob('ffmpeg*.exe'))
    with subprocess.Popen([str(exe),'-v','error','-nostdin','-y','-i',str(src),'-c:a','libmp3lame','-b:a','128k',str(mp3)],creationflags=subprocess.CREATE_NO_WINDOW) as proc:
        while proc.poll() is None:
            if stop():
                proc.terminate()
                raise n.Stopped()
            time.sleep(.08)
        if proc.returncode or not mp3.stat().st_size:raise RuntimeError('MP3 编码失败，缓存已保留')

def readwav(file):
    with wave.open(str(file),'rb') as w:return w.readframes(w.getnframes())
def pauses(j,g,prev):
    if not prev:return 0
    if g['kind']=='chapter':return int(.65*R)
    if prev['kind']=='chapter':return int(.38*R)
    if not speech(j,g) or not speech(j,prev):return int(.18*R)
    return int(R*(.23 if '\n' in j['text'][prev['a']:g['a']] else .06))

def adaptive_gap(cache,g,prev,gap):
    # 不剪音频，只缩短额外插入的零样本。章节、符号停顿保留。
    if not prev or gap<=1440 or any(x['kind'] in ('chapter','break','heading') for x in [g,prev]):return gap
    import numpy as np
    def quiet(record,tail):
        with wave.open(str(cache/record['file']),'rb') as w:
            count=min(12000,w.getnframes()//240*240)
            if tail:w.setpos(w.getnframes()-count)
            frames=np.frombuffer(w.readframes(count),'<i2').astype('f').reshape(-1,240)
        if tail:frames=frames[::-1]
        active=np.flatnonzero((frames**2).mean(axis=1)>130**2)
        return int(active[0])*240 if len(active) else count
    return min(gap,max(1440,gap+4800-quiet(prev,True)-quiet(g,False)))

def cache_key(j,g,value,fingerprint):
    a,z=g['a'],g['z']
    r=j['cast'][g['role']]
    take=[j['takes'].get(x,'') for x in g['ids']]
    key=digest(['v1',n.MODEL,n.DECODER,g['ids'],a,z,value,fingerprint,r['lang'],r['sampling'],take])
    if r.get('mode')=='目标语适配' and value:key=digest([key,'adapt-v1'])
    # 精确到最终 PCM 组；已拆分的长句仍沿用原拆分树。
    variant=j.get('group_takes',{}).get(f'{a}:{z}')
    if variant:key=digest([key,'repair',variant])
    return key

def make(folder,j,stop,note,only=None,trial=None,batch=None):
    units=batch.units if batch else j['units']
    plan=[trial] if trial else groups(j,units if batch else None)
    if only is not None:plan=[g for g in plan if only in g['ids']]
    if not plan:raise ValueError('不能试读跳过的单元')
    bank=voices()
    cache=folder/'cache'
    cache.mkdir(exist_ok=True)
    engine=None
    stream=Writer(folder)
    if batch:stream.close()  # 无人值守时不重复写入整章试听 PCM
    items=[]
    rendered=hits=0
    hashes={}
    for g in plan:
        r=j['cast'][g['role']]
        v=r['styles'].get(g['emotion']) or r['voice']
        if speech(j,g) and v not in bank:
            stream.close()
            raise ValueError('请先为 '+r['name']+' 绑定可用的完整 ICL')
        if v in bank and v not in hashes:hashes[v]=b.fingerprint(bank[v])
    def take_for(j,g):
        return (j.get('group_takes',{}).get(f"{g['a']}:{g['z']}") or
                any(j['takes'].get(k) for k in g['ids']))

    def resolve_voice(v,r):
        nonlocal engine
        if engine is None:
            note('加载 Q8 模型与解码器…')
            engine=batch.session() if batch else Session()
        source=bank[v]
        if r.get('mode')=='目标语适配':
            source=engine.adapted(source,r['lang'],stop,note)
        return source

    def one(g,depth=0):
        nonlocal engine,rendered,hits
        if stop():raise n.Stopped()
        a,z=g['a'],g['z']
        r=j['cast'][g['role']]
        v=r['styles'].get(g['emotion']) or r['voice']
        value=speech(j,g)
        key=cache_key(j,g,value,hashes.get(v))
        path=cache/(key+'.wav')
        info=path.with_suffix('.json')
        split=path.with_suffix('.split')
        def divide(mid):
            if not a<mid<z:raise ValueError('拆分边界错误')
            for lo,hi in [(a,mid),(mid,z)]:
                ids=[u['id'] for u in units if u['id'] in g['ids'] and u['a']<hi and u['b']>lo]
                one(dict(g,a=lo,z=hi,ids=ids),depth+1)
        if split.is_file():return divide(int(split.read_text()))
        valid=False
        if info.exists() and b.frames(path):
            try:
                meta=json.loads(info.read_text('utf8'))
                valid=meta['hash']==b.fingerprint(path) and meta['frames']==b.frames(path)
            except (ValueError,KeyError):pass
        stream.mark(a,z,j['text'])
        if valid:
            hits+=1
            stream.cached(path)
        else:
            if value:
                source=resolve_voice(v,r)
                for attempt in range(2):
                    try:
                        # 首次始终朗读原文。若短促感叹词无有效输出，重试仅去掉重复停顿。
                        spoken=duration_text(value) if attempt else value
                        pcm,meta=engine.render(spoken,source,r['lang'],r['sampling'],stop,stream.push)
                        if spoken!=value:meta['pause_retry']=True
                        meta['issues']=checks.inspect_pcm(pcm,b.estimate(value,r['lang']))
                        if any(bad for _,_,bad in meta['issues']):raise n.Suspect('波形异常')
                        rendered+=1
                        break
                    except n.Suspect as exc:
                        print(f"疑似异常 字符[{a},{z}) 角色 {g['role']} 尝试 {attempt+1} {exc}",flush=True)
                        stream.rollback()
                        if not attempt:
                            stream.mark(a,z,j['text'])
                            continue
                        s=j['text'][a:z]
                        if depth>=6 or len(value)<6:raise
                        sec=b.estimate(s,r['lang'])
                        mid=a+b.boundary(s,r['lang'],sec/2,sec*.22,sec*.78)
                        if not all(b.spoken_text(x) for x in [s[:mid-a],s[mid-a:]]):raise
                        write_text_atomic(split,str(mid))
                        return divide(mid)
            else:
                pcm=bytes(2*int(R*b.PAUSE_SECONDS))
                stream.push(pcm)
                meta=dict(edges=[],issues=[])
            b.write_pcm(path,[pcm],stop)
            meta.update(hash=b.fingerprint(path),frames=b.frames(path),source=[a,z],sampling=r['sampling'])
            write_json_atomic(info,meta)
        original=path
        original_frames=meta['frames']
        action=None
        # 人工选定的版本优先。质检发生在调速之前，保留底稿和源坐标。
        if batch and j.get('chapter_qc') and value and (meta['issues'] or meta['frames']>=5*R) and not take_for(j,g):
            import chapter_qc
            def retry_short(prompt):
                note('质检 · 仅重读异常感叹声…')
                source=resolve_voice(v,r)
                return engine.render(prompt,source,r['lang'],r['sampling'],stop)
            path,meta,action=chapter_qc.auto(path,meta,value,r['lang'],retry_short,stop)
        step=r['speed'] if value else 20
        if step not in range(5,101):raise ValueError('语速超出范围')
        fx=quality.effects(r.get('effects',j.get('effects')))
        if not value:fx=quality.effects()
        fxkey=digest([key,meta['hash'],fx,step])
        final=cache/(fxkey+'.mix.wav')
        if step==20 and not any(fx.values()):final=path
        elif not b.frames(final):
            converted=quality.process(path,step,fx,meta['edges'],stop) if any(fx.values()) else b.adjusted(path,step,stop)
            converted.replace(final)
        frames=b.frames(final)
        if frames<1:raise ValueError('调速后音频损坏')
        items.append(dict(g,raw=path.name,file=final.name,frames=frames,raw_frames=meta['frames'],voice=v,
                     issues=meta['issues'],step=step,precision='group_pcm',fallback=g['emotion']!='默认' and not r['styles'].get(g['emotion'])))
        if action:items[-1].update(qc=action,original=original.name,raw=original.name,raw_frames=original_frames)
    try:
        for i,g in enumerate(plan):
            note(f"{i+1} / {len(plan)}   {j['cast'][g['role']]['name']}   {speech(j,g)[:20]}",i,len(plan))
            one(g)
    finally:
        stream.close()
        if engine and not batch:engine.close()
    used=[i for g in items for i in g['ids']]
    assert list(dict.fromkeys(used))==list(dict.fromkeys(i for g in plan for i in g['ids']))
    if trial:return items
    if only is not None and len(items)==1:return cache/items[0]['file']
    note(f'拼接导出 · 新生成 {rendered} · 复用 {hits}',len(plan),len(plan))
    return publish(folder,j,items,rendered,hits,stop,only,chapter=batch.stage if batch else None,chapter_files=getattr(batch,"chapter_files",True))

def subtitles(edition,j,items):
    srt=[];lrc=[]
    for g in items:
        if not speech(j,g):continue
        s=' '.join(j['text'][g['a']:g['z']].split())
        srt.append(f"{len(srt)+1}\n{fmt(g['start'],1000)} --> {fmt(g['end'],1000)}\n{s}\n")
        lrc.append(fmt(g['start'],100)+s)
    write_text_atomic(edition/'完整配音.srt','\n'.join(srt))
    write_text_atomic(edition/'完整配音.lrc','\n'.join(lrc))

def publish(folder,j,items,rendered,hits,stop,only=None,previous=None,chapter=None,chapter_files=True):
    cache=folder/'cache'
    pos=start=0
    prev=None
    volumes=[]
    raw=0
    for i,g in enumerate(items):
        gap=pauses(j,g,prev)
        if j.get("compact"):gap=adaptive_gap(cache,g,prev,gap)
        span=max(raw+gap+g['raw_frames'],pos-start+gap+g['frames'])
        if i and (span>240*R or (pos-start>=180*R and span>203*R)):
            volumes.append([])
            start=pos
            raw=0
        if not volumes:volumes.append([])
        raw+=gap+g['raw_frames']
        pos+=gap
        g.update(start=pos,end=pos+g['frames'],gap=gap,volume=len(volumes))
        volumes[-1].append(g)
        pos=g['end']
        prev=g
    if pos*2>4294900000:raise ValueError('超过 WAV 4GB 容量，请按章导出。缓存已保存。')
    edition=chapter or folder/'editions'/(time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:6])
    edition.mkdir(parents=True)
    def blocks(seq):
        for g in seq:
            if stop():raise n.Stopped()
            yield bytes(g['gap']*2)
            yield readwav(cache/g['file'])
    dst=edition/'完整配音.wav'
    b.write_pcm(dst,blocks(items),stop)
    if only:return dst
    if b.frames(dst)!=pos:raise RuntimeError('时间轴校验失败')
    for k,seq in enumerate(volumes if not chapter else [],1):
        b.write_pcm(edition/f'分段_{k:03}.wav',blocks(seq),stop)
    if chapter_files:subtitles(edition,j,items)
    write_json_atomic(edition/'timeline.json',dict(rate=R,frames=pos,revision=j['revision'],groups=items,rendered=rendered,hits=hits))
    if not chapter:write_json_atomic(edition/'project.json',j)
    if chapter_files:encode(dst,dst.with_suffix('.mp3'),stop)
    if stop():raise n.Stopped()
    if previous is not None or chapter:return dst
    write_json_atomic(folder/'latest.json',dict(dir=edition.name,revision=j['revision'],digest=digest(j)))
    return dst

def main():
    folder=b.safe_dir(Path(sys.argv[1]))
    req=json.loads((folder/'request.json').read_text('utf8'))
    def note(msg,i=0,total=1,state='busy',result=''):
        write_json_atomic(folder/'status.json',dict(msg=msg,i=i,total=total,state=state,result=str(result)))
    try:
        with exclusive():
            if req['action']=='cached_exports':
                from export_jobs import execute
                result=execute(folder,load(folder),req,lambda:(folder/'stop.flag').exists(),note)
            elif req['action']=='m4b':
                from audiobook import export
                result=export(folder,load(folder),req,lambda:(folder/'stop.flag').exists(),note)
            elif req['action']=='chapters':
                from chapters import run
                result=run(folder,load(folder),req,lambda:(folder/'stop.flag').exists(),note,make)
            elif req['action'] in ('retake','replace'):
                from repair import execute
                result=execute(folder,req,lambda:(folder/'stop.flag').exists(),note,make,publish)
            elif req['action']=='voice':
                e=Session()
                try:result=e.extract(Path(req['path']),req['text'],req['name'])
                finally:e.close()
            else:
                j=load(folder)
                if req.get('unit'):
                    unit=next(x for x in j['units'] if x['id']==req['unit'])
                    if unit['skip'] or unit['review'] or unit['role']=='unknown':raise ValueError('请先确认角色并取消跳过。')
                    if req.get('take'):j['takes'][unit['id']]=req['take']
                    for x in j['units']:
                        if x['review'] or x['role']=='unknown':x['skip']='试读范围外'
                result=make(folder,j,lambda:(folder/'stop.flag').exists(),note,req.get('unit'))
        note('完成',1,1,'ok',result)
    except n.Stopped:note('已停止，已完成的缓存可续用',state='stop')
    except BaseException as exc:
        traceback.print_exc()
        note(str(exc)[:160],state='error')
        sys.exit(1)
if __name__=='__main__':main()

