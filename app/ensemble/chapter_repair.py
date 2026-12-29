"""分章定位、局部发布和影响估算。"""
import copy,uuid
from scriptbook import digest,b,load,save,voices,write_json_atomic
import chapters as ch
import produce
from voiceset import n

def base(folder,j,c):
    if ch.summary(c)!='完成':raise ValueError('本章尚未生成或设置已变，请先续跑')
    directory=folder/ch.OUT/c['record']['dir']
    info=ch.read(directory/'timeline.json')
    if info['frames']!=c['record']['frames']:raise ValueError('时间轴不匹配')
    ref=dict(chapter=c['num'],key=c['key'],dir=directory.name,digest=digest(j),timeline=digest(info))
    return ref,directory,info['groups']

def source(folder,j,expected):
    c=ch.catalog(folder,j)[expected['chapter']-1]
    item=base(folder,j,c)
    if expected!=item[0]:raise ValueError('章节或版本已经变化，请重新选择')
    return item

def activate(folder,ref,updated):
    old=load(folder)
    source(folder,old,ref)
    rows=ch.catalog(folder,updated)
    if ch.summary(rows[ref['chapter']-1])!='完成':raise ValueError('目标章节文件缺失或已变化')
    save(folder,updated)
    try:ch.playlist(folder,rows)
    except Exception:
        save(folder,old)
        raise

def replace(folder,old,j,items,index,g,rows,stop,publish):
    num=old['chapter']
    c=ch.catalog(folder,j)[num-1]
    root=folder/ch.OUT
    token=uuid.uuid4().hex[:8]
    tmp=root/('.building-'+token)
    name=old['dir'].rsplit(' · ',1)[0]+' · '+token
    final=root/name
    try:
        publish(folder,j,items,0,len(items),stop,chapter=tmp)
        meta=ch.read(tmp/'timeline.json')
        sizes={ext:(tmp/('完整配音.'+ext)).stat().st_size for ext in ch.FORMATS}
        if not all(sizes.values()):raise ValueError('分章成品不完整')
        span=f"{g['a']}:{g['z']}"
        previous=load(folder).get('group_takes',{}).get(span)
        write_json_atomic(tmp/'repair.json',dict(parent=old['dir'],key=old['key'],span=span,
            previous=previous,index=index,old=g['file'],new=[r['file'] for r in rows]))
        if stop():raise n.Stopped()
        tmp.rename(final)
        state=ch.read(folder/ch.STATE)
        state[c['key']]=dict(state='完成',num=num,title=c['title'],dir=name,
            frames=meta['frames'],sizes=sizes,rendered=0,hits=len(items))
        write_json_atomic(folder/ch.STATE,state)
        activate(folder,old,j)
        import os
        if os.environ.get('TINGLAN33'):
            from episode_subs import refresh
            refresh(folder,j,stop,lambda *_:None)
        return final/'完整配音.wav'
    finally:
        if tmp.exists():
            for file in ('完整配音.wav','完整配音.mp3','完整配音.srt','完整配音.lrc','timeline.json','repair.json','完整配音.partial'):
                (tmp/file).unlink(missing_ok=True)
            try:tmp.rmdir()
            except OSError:pass

def revert(folder,j,c):
    ref,directory,_=base(folder,j,c)
    rec=ch.read(directory/'repair.json')
    if not rec:raise ValueError('本章没有可撤回的局部重读')
    updated=copy.deepcopy(j)
    takes=updated['group_takes']
    if rec['previous']:takes[rec['span']]=rec['previous']
    else:takes.pop(rec['span'],None)
    if not takes:updated.pop('group_takes')
    updated['revision']+=1
    prev=ch.catalog(folder,updated)[c['num']-1]
    if prev['key']!=rec['key'] or prev['record'].get('dir')!=rec['parent']:
        raise ValueError('旧章已变化，保留当前版本')
    activate(folder,ref,updated)
    return updated

def estimates(folder,j,rows):
    # 预览只读缓存索引与文件大小，正式合成再校验实际 WAV 摘要。
    bank=voices()
    cache=folder/'cache'
    fingerprints={}
    def count(g,units):
        value=produce.speech(j,g)
        if not value:return 0,0
        r=j['cast'][g['role']]
        v=r['styles'].get(g['emotion']) or r['voice']
        if v not in fingerprints:fingerprints[v]=b.fingerprint(bank[v])
        key=produce.cache_key(j,g,value,fingerprints[v])
        path=cache/(key+'.wav')
        split=path.with_suffix('.split')
        if split.exists():
            mid=int(split.read_text('utf8'))
            if not g['a']<mid<g['z']:raise ValueError('拆分索引损坏')
            calls=hits=0
            for a,z in [(g['a'],mid),(mid,g['z'])]:
                ids=[u['id'] for u in units if u['id'] in g['ids'] and u['a']<z and u['b']>a]
                x,y=count(dict(g,a=a,z=z,ids=ids),units)
                calls+=x;hits+=y
            return calls,hits
        try:
            meta=ch.read(path.with_suffix('.json'),{})
            if meta.get('frames') and meta.get('hash') and path.stat().st_size==44+2*meta['frames']:return 0,1
        except (OSError,ValueError,TypeError):pass
        return 1,0
    summary=[]
    for c in rows:
        calls=hits=0
        if c['reason']:action=c['reason']
        elif ch.summary(c)=='完成':action='成品复用'
        else:
            for g in produce.groups(j,c['units']):
                x,y=count(g,c['units']);calls+=x;hits+=y
            action='需要合成' if calls else '仅后期 / 导出'
        summary.append((c['num'],c['title'],action,calls,hits))
    return summary

