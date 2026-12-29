"""章节切分、独立发布和串行断点队列。章节定义仅用于导出，不改话本单元。"""
from pathlib import Path
import ctypes,json,re,shutil,time,uuid,traceback
from scriptbook import (digest,slice_of,validate,write_json_atomic,write_text_atomic,
                        b,voices)
from voiceset import Session,n

OUT='分章成品'
MAP='chapter-map.json'
STATE='chapter-state.json'
FORMATS=('wav','mp3','srt','lrc')
def read(file,default=None):
    return json.loads(file.read_text('utf-8-sig')) if file.is_file() else default

def boundaries(folder,j):
    data=read(folder/MAP)
    if data and data['sha']==j['sha']:
        cuts={int(k):v for k,v in data['starts'].items()}
        if not set(cuts).issubset({u['a'] for u in j['units']}):
            raise ValueError('原文单元边界已改动，请恢复自动分章后再调整。')
        return cuts
    if j.get('reader_headings'):
        starts={u['a'] for u in j['units']}
        return {int(k):v for k,v in j['reader_headings'].items() if int(k) in starts}
    cuts={}
    for u in j['units']:
        s=slice_of(j,u).strip()
        if u['kind']=='chapter' or (u['kind'] in ('narration','heading') and len(s)<=64 and
            re.fullmatch(r'(?:序章|序言|楔子|尾声|后记|终章|番外|前言|Chapter\s+\d+)(?:[ ：:·　\-].*)?',s,re.I)):
            cuts[u['a']]=s.splitlines()[0][:50]
    cuts.setdefault(0,'卷首' if cuts else '正文')
    return cuts

def store(folder,j,cuts):
    if 0 not in cuts:raise ValueError('必须保留起始位置')
    write_json_atomic(folder/MAP,dict(sha=j['sha'],starts=cuts))

def catalog(folder,j):
    validate(j)
    cuts=boundaries(folder,j)
    rows=[]
    bank=voices()
    hashes={}
    take_ranges={}
    for key,take in j.get('group_takes',{}).items():
        take_ranges.setdefault(int(key.split(':')[0]),[]).append([key,take])
    for idx,u in enumerate(j['units']):
        if u['a'] in cuts:
            rows.append(dict(start=u['a'],title=cuts[u['a']],index=idx,num=len(rows)+1,units=[],reason='',roles=set()))
        c=rows[-1];c['units'].append(u);c['end']=u['b']
        if u['skip']:continue
        if u['review'] or u['role']=='unknown':
            if not c['reason']:c['reason']=f'第 {idx+1} 行待确认'
            continue
        c['roles'].add(u['role'])
    import bisect
    starts=[c['start'] for c in rows]
    for a,values in take_ranges.items():
        rows[bisect.bisect_right(starts,a)-1].setdefault('variants',[]).extend(values)
    state=read(folder/STATE,{})
    for c in rows:
        if not any(not u['skip'] and u['kind']!='break' for u in c['units']):
            c['reason']='本章无朗读内容'
        refs={}
        for k in sorted(c['roles']):
            r=j['cast'][k]
            for name in {r['styles'].get(u['emotion']) or r['voice'] for u in c['units'] if u['role']==k and not u['skip'] and u['kind']!='break'}:
                if name not in bank:
                    if not c['reason']:c['reason']=r['name']+' 缺少音色'
                    continue
                if name not in hashes:hashes[name]=b.fingerprint(bank[name])
                refs[name]=hashes[name]
        c['key']=digest(['chapter1',n.MODEL,n.DECODER,c['num'],c['title'],c['units'],
            {k:j['cast'][k] for k in sorted(c['roles'])},refs,j.get('effects'),j.get('compact'),
            [j['takes'].get(u['id']) for u in c['units']],c.get('variants')])
        if j.get('pronunciations'):
            from manuscript import chapter_rules
            relevant=chapter_rules(j,c)
            if relevant:c['key']=digest([c['key'],relevant])
        if j.get('chapter_qc'):
            from chapter_qc import VERSION
            c['key']=digest([c['key'],VERSION])
        c['record']=state.get(c['key'],{})
        rec=c['record']
        if rec.get('state')=='完成' and not intact(folder,rec):
            c['record']={'state':'待修复','error':'导出文件缺少或长度异常'}
    return rows

def intact(folder,rec):
    try:
        base=folder/OUT/rec['dir']
        return (Path(rec['dir']).name==rec['dir'] and rec['dir'] not in ('.','..') and
            b.frames(base/'完整配音.wav')==rec['frames'] and
            (base/'完整配音.wav').stat().st_size==rec['sizes']['wav']>0
            and (base/'timeline.json').is_file())
    except (OSError,KeyError,TypeError):return False

def summary(c):
    if c['reason']:return '待处理'
    state=c['record'].get('state','待生成')
    return '待续跑' if state=='生成中' else state

def playlist(folder,rows):
    lines=['#EXTM3U']
    for c in rows:
        if summary(c)=='完成':
            rec=c['record']
            lines.extend([f"#EXTINF:{round(rec['frames']/24000)},{c['num']:04} {c['title']}",rec['dir']+('/完整配音.mp3' if (folder/OUT/rec['dir']/'完整配音.mp3').is_file() else '/完整配音.wav')])
    write_text_atomic(folder/OUT/'按章播放.m3u8','\n'.join(lines)+'\n')

def request(j,rows,selected):
    return dict(action='chapters',revision=digest(j),keys=[r['key'] for r in rows if r['num'] in selected])

class Batch:
    engine=None
    def session(self):
        if self.engine is None:self.engine=Session()
        return self.engine
    def close(self):
        if self.engine:
            engine,self.engine=self.engine,None
            engine.close()

def run(folder,j,req,stop,note,make):
    rows=catalog(folder,j)
    wanted=set(req['keys'])
    tasks=[c for c in rows if c['key'] in wanted]
    if req['revision']!=digest(j) or not tasks or len(tasks)!=len(wanted):
        raise ValueError('项目、参考音色或章节已变化，请重新选择章节')
    out=folder/OUT;out.mkdir(exist_ok=True)
    state=read(folder/STATE,{})
    batch=Batch()
    batch.chapter_files=req.get('exports',{}).get('chapters',True)
    total=len(tasks)
    def record(c,status,**more):
        state[c['key']]=c['record']=dict(state=status,num=c['num'],title=c['title'],**more)
        write_json_atomic(folder/STATE,state)
    def report():
        playlist(folder,rows)
        lines=[f"{c['num']:04}  {summary(c)}  {c['title']}  "+(c['reason'] or c['record'].get('error','')) for c in rows]
        write_text_atomic(out/'进度与异常.txt','\n'.join(lines))
    # 运行时保持系统唤醒，结束后恢复原电源策略，不改变显示器设置。
    power=ctypes.windll.kernel32.SetThreadExecutionState
    power(0x80000001)
    try:
        report()
        for pos,c in enumerate(tasks):
            if stop():raise n.Stopped()
            if c['reason']:
                record(c,'待处理',error=c['reason'])
                continue
            if summary(c)=='完成':
                if batch.chapter_files:
                    from export_jobs import ensure
                    rec=c['record']
                    before=dict(rec['sizes'])
                    ensure(folder,j,c,rec,True,stop)
                    if before!=rec['sizes']:
                        state[c['key']]=rec
                        write_json_atomic(folder/STATE,state)
                continue
            label=f"{pos+1}/{total}  {c['title'][:18]}"
            def progress(msg,i=0,count=1):
                note(label+'  '+msg,pos+i/max(1,count),total)
            batch.units=c['units']
            for attempt in range(2):
                if stop():raise n.Stopped()
                if shutil.disk_usage(out).free<256*1024**2:raise ValueError('磁盘剩余空间不足 256 MB，已暂停')
                token=uuid.uuid4().hex[:8]
                batch.stage=out/('.building-'+token)
                record(c,'生成中',attempt=attempt+1)
                try:
                    progress('自动重试' if attempt else '准备中')
                    make(folder,j,stop,progress,batch=batch)
                    meta=read(batch.stage/'timeline.json')
                    sizes={ext:(batch.stage/('完整配音.'+ext)).stat().st_size for ext in (FORMATS if batch.chapter_files else ('wav',))}
                    if not all(sizes.values()) or b.frames(batch.stage/'完整配音.wav')!=meta['frames']:
                        raise ValueError('导出不完整')
                    if stop():raise n.Stopped()
                    name=re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',c['title'])[:32].strip(' .') or '正文'
                    final=out/f"{c['num']:04} {name} · {token}"
                    batch.stage.rename(final)
                    record(c,'完成',dir=final.name,frames=meta['frames'],sizes=sizes,
                        rendered=meta['rendered'],hits=meta['hits'])
                    if batch.engine:batch.engine.records.clear()
                    break
                except n.Stopped:
                    record(c,'已停止')
                    raise
                except Exception as exc:
                    traceback.print_exc()
                    batch.close()
                    if stop():
                        record(c,'已停止')
                        raise n.Stopped()
                    if attempt or isinstance(exc,(ValueError,OSError)) or '显存不足' in str(exc):
                        record(c,'失败',error=str(exc).replace('\n',' ')[:140] or type(exc).__name__)
                        if '显存不足' in str(exc) or isinstance(exc,OSError) and exc.errno==28:raise
                        break
                finally:
                    # 只清理本次未发布的临时文件，保留已生成的音频组。
                    for name in ('完整配音.wav','完整配音.mp3','完整配音.srt','完整配音.lrc','timeline.json','完整配音.partial'):
                        (batch.stage/name).unlink(missing_ok=True)
                    if batch.stage.exists():
                        try:batch.stage.rmdir()
                        except OSError:pass
            report()
    finally:
        power(0x80000000)
        batch.close()
        report()
        if j.get('chapter_qc'):
            try:
                import chapter_qc
                chapter_qc.report(folder,j,rows)
            except Exception:
                traceback.print_exc()
    if req.get('sync_episodes') and not stop():
        from episode_subs import refresh
        refresh(folder,j,stop,note,req.get('exports',{}).get('minutes',0))
    return out

