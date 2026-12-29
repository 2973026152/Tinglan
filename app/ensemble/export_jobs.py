"""导出只消费已完成的章或其声音组缓存，不调用合成。"""
import tempfile,re,wave
from pathlib import Path
import chapters as ch
import produce as p
from scriptbook import digest,load,write_json_atomic,write_text_atomic,b
from voiceset import n

def ensure(folder,j,c,rec,chapter_files,stop):
    if rec.get('state')!='完成':raise ValueError('尚无完成的分章缓存')
    name=rec['dir']
    home=folder/ch.OUT
    base=home/name
    if base.resolve().parent!=home.resolve() or Path(name).name!=name:raise ValueError('章节路径异常')
    meta=ch.read(base/'timeline.json',{})
    items=meta.get('groups',[])
    if not items or meta.get('rate')!=24000 or meta.get('frames')!=rec['frames']:
        raise ValueError('缺少有效章节时间轴')
    ids=list(dict.fromkeys(k for g in items for k in g['ids']))
    if ids!=[u['id'] for u in c['units'] if not u['skip']]:raise ValueError('章节与当前正文不匹配')
    pos=0
    for g in items:
        if g['gap']<0 or pos+g['gap']!=g['start'] or g['end']!=g['start']+g['frames']:
            raise ValueError('时间轴不连续')
        pos=g['end']
    if pos!=rec['frames']:raise ValueError('章节长度不符')
    wav=base/'完整配音.wav'
    def chunks():
        for g in items:
            if stop():raise n.Stopped()
            if not re.fullmatch(r'[0-9a-f]{64}(?:\.mix)?\.wav',g['file']):raise ValueError('缓存路径异常')
            src=folder/'cache'/g['file']
            if b.frames(src)!=g['frames']:raise ValueError('缺少声音组缓存，请检查源文件')
            yield bytes(g['gap']*2)
            yield p.readwav(src)
    with tempfile.TemporaryDirectory(dir=base,prefix='.export-') as tmp:
        temp=Path(tmp)
        if b.frames(wav)!=pos or wav.stat().st_size!=rec['sizes']['wav']:
            restored=temp/wav.name
            b.write_pcm(restored,chunks(),stop)
            if b.frames(restored)!=pos or restored.stat().st_size!=rec['sizes']['wav']:raise ValueError('无法还原章节母版')
            restored.replace(wav)
        if not chapter_files:return
        def valid(ext):
            path=wav.with_suffix('.'+ext)
            return path.is_file() and path.stat().st_size==rec['sizes'].get(ext,0)>0
        if not valid('srt') or not valid('lrc'):p.subtitles(temp,j,items)
        if not valid('mp3'):p.encode(wav,temp/'完整配音.mp3',stop)
        if stop():raise n.Stopped()
        for file in temp.iterdir():
            if not file.stat().st_size:raise ValueError('导出空文件')
            rec['sizes'][file.suffix[1:]]=file.stat().st_size
            file.replace(base/file.name)

def execute(folder,j,req,stop,note):
    import episodes,audiobook
    if digest(j)!=req['revision']:raise ValueError('项目已改变，请重新选择导出')
    options=req['exports']
    if not any(options.values()):raise ValueError('请选择导出项目')
    state=ch.read(folder/ch.STATE,{})
    rows=ch.catalog(folder,j)
    wanted=set(req['keys'])
    chosen=[c for c in rows if c['key'] in wanted]
    if not chosen or [c['key'] for c in chosen]!=req['keys']:raise ValueError('选角或章节已改变')
    for i,c in enumerate(chosen):
        if stop():raise n.Stopped()
        note(f"核对分章缓存 {i+1}/{len(chosen)}",i,len(chosen))
        rec=state.get(c['key'],{})
        if c['reason'] or not rec:
            raise ValueError(f"第 {c['num']} 章无当前版本缓存，未启动合成")
        before=dict(rec.get('sizes',{}))
        try:ensure(folder,j,c,rec,options['chapters'],stop)
        except ValueError as ex:raise ValueError(f"第 {c['num']} 章 · {ex}，未启动合成") from ex
        if before!=rec['sizes']:write_json_atomic(folder/ch.STATE,state)
    paths=[]
    if options['chapters']:
        ch.playlist(folder,ch.catalog(folder,j))
        paths.append(folder/ch.OUT)
    if options['book']:
        paths.append(audiobook.export(folder,j,dict(keys=req['keys'],title=folder.name),stop,note))
    if options['minutes']:
        book=episodes.plan(folder,j,options['minutes'])
        target,_=episodes.export(folder,book,stop,note)
        paths.append(target)
    write_text_atomic(folder/'本次导出.txt','\n'.join(map(str,paths)))
    return paths[0] if len(paths)==1 else folder

