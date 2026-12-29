"""追加 TXT 时保留旧章原坐标和缓存。独立快照用于恢复。"""
from pathlib import Path
import copy,time,uuid,re
import chapters as ch
from scriptbook import load,project,validate,hb,write_json_atomic,write_text_atomic,digest
from voiceset import exclusive
import manuscript
import episodes as ep

def registry(path):
    return list((path/ep.CACHE).glob('* · *.json'))

def snapshot(path,j):
    token=time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:6]
    snap=path/'追加历史'/token
    snap.mkdir(parents=True)
    write_json_atomic(snap/'工程.json',dict(project=j,chapters=ch.read(path/ch.MAP),
             series={p.name:ch.read(p) for p in registry(path)}))
    return token

def install(path,j,manual):
    validate(j)
    write_text_atomic(path/'source.txt',j['text'])
    if manual:write_json_atomic(path/ch.MAP,manual)
    else:(path/ch.MAP).unlink(missing_ok=True)
    write_json_atomic(path/'project.json',j)

def append(path,j,text,title):
    if not text.strip():raise ValueError('追加内容为空')
    if j['text'].endswith(text) and len(text)>12:raise ValueError('与书末内容重复，已取消')
    extra=('\n' if not j['text'].endswith('\n') and not text.startswith('\n') else '')+text
    part=project(extra)
    _,marks,sections=manuscript.scan(extra)
    manuscript.apply(part,marks,sections,manuscript.DEFAULT,set())
    cuts=ch.boundaries(path,j)
    offset=len(j['text'])
    out=copy.deepcopy(j)
    out.setdefault('prefix_history',{})[j['sha'][:16]]=offset
    out['text']+=extra
    out['sha']=hb.sha256_text(out['text'])
    for u in part['units']:
        u['a']+=offset;u['b']+=offset
        u['id']=f"{out['sha'][:16]}-{u['a']}-{u['b']}"
        if u['kind']=='narration':u['role']=j['view']
        out['units'].append(u)
    for n,s in part['reader_headings'].items():
        cuts[int(n)+offset]=title[:60] if s in ('正文','卷首') else s
    cuts.setdefault(offset,title[:60])
    out['reader_headings']={str(k):v for k,v in cuts.items()}
    out['revision']+=1
    validate(out)
    with exclusive():
        if load(path)!=j:raise ValueError('项目已改变，请重新打开')
        manual=ch.read(path/ch.MAP)
        out['append_parent']=snapshot(path,j)
        try:install(path,out,None)
        except Exception:
            install(path,j,manual)
            raise
    return out

def restore(path,j):
    token=j.get('append_parent','')
    if not re.fullmatch(r'\d{8}-\d{6}-[a-f0-9]{6}',token):raise ValueError('没有可恢复的追加记录')
    data=ch.read(path/'追加历史'/token/'工程.json')
    with exclusive():
        if load(path)!=j:raise ValueError('项目已变化')
        current=snapshot(path,j)
        try:
            install(path,data['project'],data['chapters'])
            for name,record in data['series'].items():
                if Path(name).name!=name or not name.endswith('.json'):raise ValueError('无效分集记录')
                write_json_atomic(path/ep.CACHE/name,record)
            for reg in registry(path):
                if reg.name not in data['series']:reg.unlink()
            ch.playlist(path,ch.catalog(path,data['project']))
        except Exception:
            saved=ch.read(path/'追加历史'/current/'工程.json')
            install(path,j,saved['chapters'])
            for name,v in saved['series'].items():write_json_atomic(path/ep.CACHE/name,v)
            raise
    return data['project']

