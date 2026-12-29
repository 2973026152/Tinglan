"""成品局部重读。A 始终来自已发布版本，确认前不改任务。"""
import copy,json,re,wave
from scriptbook import b,load,save,validate,voices,digest,write_json_atomic
from voiceset import n

def read(path):
    return json.loads(path.read_text('utf-8-sig'))

def edition(folder,name):
    if not re.fullmatch(r'\d{8}-\d{6}-[0-9a-f]{6}',name):raise ValueError('版本号无效')
    return folder/'editions'/name

def current(folder,j,expected=None):
    if expected and 'chapter' in expected:
        from chapter_repair import source
        return source(folder,j,expected)
    latest=read(folder/'latest.json')
    if (expected and latest!=expected) or latest['digest']!=digest(j):
        raise ValueError('项目或成品已经变化。请先生成当前版本，再重读。')
    src=edition(folder,latest['dir'])
    if digest(read(src/'project.json'))!=latest['digest']:raise ValueError('项目快照校验失败')
    timeline=read(src/'timeline.json')
    if b.frames(src/'完整配音.wav')!=timeline['frames']:raise ValueError('成品音频长度异常')
    return latest,src,timeline['groups']

def audio_path(folder,g):
    if not re.fullmatch(r'[0-9a-f]{64}(?:\.mix)?\.wav',g['file']):raise ValueError('缓存路径无效')
    path=folder/'cache'/g['file']
    if b.frames(path)!=g['frames']:raise ValueError('所需缓存缺失，请先生成 / 续跑')
    return path

def sample(folder,take):
    if not re.fullmatch('[0-9a-f]{32}',take):raise ValueError('候选编号无效')
    return folder/'cache'/('try-'+take+'.wav')

def activate(folder,j,src,expected):
    # 成品和快照已完成后才切换指针，写入故障回退原项目。
    old=load(folder)
    if digest(old)!=expected['digest'] or read(folder/'latest.json')!=expected:
        raise ValueError('版本已变化，本次未切换')
    validate(j)
    if j['text']!=old['text'] or digest(read(src/'project.json'))!=digest(j):
        raise ValueError('版本与项目不一致')
    new=dict(dir=src.name,revision=j['revision'],digest=digest(j))
    save(folder,j)
    try:write_json_atomic(folder/'latest.json',new)
    except Exception:
        save(folder,old)
        raise

def restore(folder,j,name):
    old,_,_=current(folder,j)
    src=edition(folder,name)
    ver=read(src/'project.json')
    if not b.frames(src/'完整配音.wav') or b.frames(src/'完整配音.wav')!=read(src/'timeline.json')['frames']:
        raise ValueError('历史音频不完整')
    activate(folder,ver,src,old)

def execute(folder,req,stop,note,make,publish):
    j=load(folder)
    old,src,items=current(folder,j,req['base'])
    i=req['index']
    g=items[i]
    if digest(g)!=req['group']:raise ValueError('时间轴已变化，请重新选择')
    take=req['take']
    path=sample(folder,take)
    meta=path.with_suffix('.json')
    updated=copy.deepcopy(j)
    updated.setdefault('group_takes',{})[f"{g['a']}:{g['z']}"]=take
    updated['revision']+=1
    fields=('a','z','ids','kind','role','emotion','boundary')
    spec={k:g[k] for k in fields}
    actor=j['cast'][g['role']]
    name=actor['styles'].get(g['emotion']) or actor['voice']
    ref=b.fingerprint(voices()[name])
    tag=digest([old,i,g,take,ref])
    if req['action']=='retake':
        rows=make(folder,updated,stop,note,trial=spec)
        from produce import pauses,adaptive_gap,readwav
        def blocks():
            prev=None
            for part in rows:
                gap=pauses(j,part,prev)
                if j.get('compact'):gap=adaptive_gap(folder/'cache',part,prev,gap)
                yield bytes(gap*2)
                yield readwav(audio_path(folder,part))
                prev=part
        b.write_pcm(path,blocks(),stop)
        write_json_atomic(meta,dict(tag=tag,rows=rows,hash=b.fingerprint(path),
                                   checks=[b.fingerprint(audio_path(folder,x)) for x in rows]))
        return path
    data=read(meta)
    if data['tag']!=tag or data['hash']!=b.fingerprint(path):
        raise ValueError('候选音频或参考已变化，请重新试读')
    rows=data['rows']
    cursor=g['a']
    for part,h in zip(rows,data['checks'],strict=True):
        if part['a']!=cursor or part['z']<=cursor or part['role']!=g['role'] or b.fingerprint(audio_path(folder,part))!=h:
            raise ValueError('候选音频已失效')
        cursor=part['z']
    if cursor!=g['z']:raise ValueError('候选范围不完整')
    # 只重新拼接，绝不因缺缓存悄悄推理其他段。与 A 的原始 PCM 比对，防止串入旧缓存。
    note('核对未修改的原声…',0,1)
    with wave.open(str(src/'完整配音.wav'),'rb') as wav:
        for idx,part in enumerate(items):
            if stop():raise n.Stopped()
            if idx==i:continue
            with wave.open(str(audio_path(folder,part)),'rb') as cached:
                wav.setpos(part['start'])
                if wav.readframes(part['frames'])!=cached.readframes(part['frames']):
                    raise ValueError('缓存与成品不符，未覆盖原版')
    note('更新音频、时间轴与字幕…',1,2)
    if 'chapter' in old:
        from chapter_repair import replace
        return replace(folder,old,updated,items[:i]+rows+items[i+1:],i,g,rows,stop,publish)
    result=publish(folder,updated,items[:i]+rows+items[i+1:],0,len(items)-1+len(rows),stop,previous=src)
    write_json_atomic(result.parent/'repair.json',dict(parent=src.name,at=i,old=g['file'],
        replacement=[x['file'] for x in rows],before=g['voice'],after=name,unchanged=len(items)-1))
    if stop():raise n.Stopped()
    activate(folder,updated,result.parent,old)
    return result

