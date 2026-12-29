"""按成品中的样本区间平移字幕。只从完整组取文本，不推测组内时间。"""
import re,os,shutil
from pathlib import Path
import chapters as ch
from scriptbook import b,write_json_atomic,write_text_atomic,load
from voiceset import n
import produce as p

def cues(j,item,timelines):
    offset=0
    for source,a,z,gap in item['blocks']:
        file=source['path'].parent/'timeline.json'
        if file not in timelines:timelines[file]=ch.read(file)['groups']
        for g in timelines[file]:
            if g['end']<=a:continue
            if g['start']>=z:break
            if g['start']<a or g['end']>z:raise ValueError('切点落在声音组内，请重新预览')
            if p.speech(j,g):
                text=' '.join(j['text'][g['a']:g['z']].split())
                yield offset+g['start']-a,offset+g['end']-a,text
        offset+=z-a+gap
    if offset!=item['frames']:raise ValueError('字幕与分集长度不一致')

def sidecars(folder,book,directory,stop,only=False):
    j=load(folder)
    timelines={}
    previous=ch.read(book['registry'],{}).get('output','')
    root=book['registry'].parent.parent/'智能分集'
    old=root/previous if previous and Path(previous).name==previous else None
    for item in book['items']:
        if stop():raise n.Stopped()
        path=directory/item['filename']
        srt=[];lrc=[]
        for a,z,text in cues(j,item,timelines):
            srt.append(f"{len(srt)+1}\n{p.fmt(a,1000)} --> {p.fmt(z,1000)}\n{text}\n")
            lrc.append(p.fmt(a,100)+text)
        for ext,content in [('.srt',srt),('.lrc',lrc)]:
            dest=path.with_suffix(ext)
            value='\n'.join(content)
            if not only and old and (old/dest.name).is_file():
                prior=old/dest.name
                if prior.read_bytes()==value.encode('utf8'):
                    shutil.copy2(prior,dest)
                    continue
            if dest.exists():
                if dest.read_text('utf-8-sig')==value:continue
                if only:
                    import uuid
                    shutil.copy2(dest,dest.with_name(dest.stem+'.旧版-'+uuid.uuid4().hex[:6]+ext))
            write_text_atomic(dest,value)

def supplement(folder,book,stop,note):
    import episodes as ep
    data=ch.read(book['registry'],{})
    if not data or len(data['items'])!=len(book['items']):raise ValueError('没有匹配的分集，请核对时长与范围。')
    target=folder/ep.OUT/data['output']
    if target.resolve().parent!=(folder/ep.OUT).resolve():raise ValueError('分集路径异常')
    for i,(item,old) in enumerate(zip(book['items'],data['items']),1):
        if stop():raise n.Stopped()
        if any(old[k]!=item[k] for k in ('anchor','frames','signature','filename','start')):
            raise ValueError('当前章节与上次发布不一致，请先更新分集。')
        path=target/item['filename']
        if not re.fullmatch('[a-f0-9]{64}',old['key']):raise ValueError('异常缓存编号')
        expected=old.get('hash') or ch.read(folder/ep.CACHE/(old['key']+'.json'),{}).get('hash')
        if not path.is_file() or b.fingerprint(path)!=expected:raise ValueError('分集文件已改变或缺少校验记录，已停止补导。')
        note(f'核验第 {i} 集',i,len(book['items']))
    if any(ep.stamp(q)!=v for q,v in book['watched'].items()):raise ValueError('源项目已变化')
    sidecars(folder,book,target,stop,True)
    if not data.get('subs'):
        if ch.read(book['registry'])!=data:raise ValueError('分集发布记录已变化，请重新预览')
        data['subs']=True
        write_json_atomic(book['registry'],data)
    return target,len(book['items'])

def refresh(folder,j,stop,note,skip_minutes=0):
    import episodes as ep
    reports=[]
    for path in (folder/ep.CACHE).glob('*.json'):
        m=re.fullmatch(r'(\d+)(分钟|章) · (全书|(\d+)至(\d+|末)章)',path.stem)
        if not m:continue
        val=int(m[1]);count=m[2]=='章'
        if not count and val==skip_minutes and m[3]=='全书':continue
        if stop():raise n.Stopped()
        try:
            data=ch.read(path)
            book=ep.plan(folder,j,val,int(m[4] or 1),int(m[5]) if m[5] and m[5]!='末' else None,False,count,data.get('copies',False))
            items=book['items']
            if len(items)==len(data['items']) and all(x['signature']==y['signature'] for x,y in zip(items,data['items'])):continue
            book['subs']=data.get('subs',True)
            target,hits=ep.export(folder,book,stop,note)
            reports.append(f"{target.name} · 共 {len(items)} 集，复用 {hits} 集")
        except n.Stopped:raise
        except Exception as exc:
            reports.append(path.stem+' · 暂未更新，请检查 '+str(exc)[:140])
    if reports:write_text_atomic(folder/'分集更新.txt','\n'.join(reports))
    return reports

