"""以原文段尾作为候选，以成品 PCM 帧确定切点。"""
import re,hashlib,subprocess,shutil,time,uuid
from bisect import bisect_left,bisect_right
import chapters as ch
from audiobook import pcm_blocks,CHAPTER_GAP
from scriptbook import b,digest,write_json_atomic,write_text_atomic
from voiceset import n

RATE=24000
OUT='智能分集'
CACHE='分集缓存'
def clock(frames):
    seconds=round(frames/RATE)
    return f'{seconds//60:02}:{seconds%60:02}'

def stamp(p):
    s=p.stat()
    return s.st_size,s.st_mtime_ns

def matching(folder,j,c,state):
    # 音色库已变化时只读同版本的唯一历史成品，不恢复旧选角或写回章节状态。
    if ch.summary(c)=='完成':return c['record'],False
    if '缺少音色' in c['reason'] and not c['record']:
        matches=[]
        for r in state:
            if (r.get('num')==c['num'] and r.get('title')==c['title'] and
                r.get('state')=='完成' and ch.intact(folder,r)):
                tl=ch.read(folder/ch.OUT/r['dir']/'timeline.json')
                if tl['revision']==j['revision']:matches.append(r)
        if len(matches)==1:return matches[0],True
    raise ValueError(f"第 {c['num']} 章没有唯一匹配的完成版。请检查章节或缩小范围。")

def scan(folder,j,lo,hi):
    watched={p:stamp(p) for p in (folder/'project.json',folder/ch.STATE,folder/ch.MAP) if p.exists()}
    state=ch.read(folder/ch.STATE,{}).values()
    rows=ch.catalog(folder,j)
    if not 1<=lo<=(len(rows) if hi is None else hi)<=len(rows):raise ValueError('请检查章节范围')
    chosen=[c for c in rows[lo-1:hi] if any(not u['skip'] and u['kind']!='break' for u in c['units'])]
    if not chosen:raise ValueError('所选章节没有朗读内容')
    text=j['text']
    sources=[];points=[];cursor=0
    pairs={'“':'”','「':'」','『':'』','‘':'’','（':'）','[':']','【':'】'}
    stack=[];last=0
    for ix,c in enumerate(chosen):
        rec,old=matching(folder,j,c,state)
        base=folder/ch.OUT/rec['dir']
        wav,info=base/'完整配音.wav',base/'timeline.json'
        for p in (wav,info):watched[p]=stamp(p)
        tl=ch.read(info);gs=tl['groups']
        frames=rec['frames']
        ids=list(dict.fromkeys(k for g in gs for k in g['ids']))
        if (tl['rate']!=RATE or tl['frames']!=frames or not gs or
            ids!=[u['id'] for u in c['units'] if not u['skip']]):
            raise ValueError(f"第 {c['num']} 章时间轴与原文单元不一致")
        gap=CHAPTER_GAP if ix<len(chosen)-1 else 0
        source=dict(num=c['num'],title=c['title'],path=wav,start=cursor,frames=frames,
                    end=cursor+frames+gap,old=old)
        sources.append(source)
        # 原文段号按非空行计。只允许在可确定的组边界切开。
        paras=[m.start()+c['start'] for m in re.finditer(r'(?m)^[^\S\r\n]*\S',text[c['start']:c['end']])]
        pos=0;prev=c['start']
        for i,g in enumerate(gs):
            a,z=g['a'],g['z']
            if not (prev<=a<z<=c['end'] and pos<=g['start']==pos+g['gap'] and
                    g['end']==g['start']+g['frames']>g['start']):
                raise ValueError(f"第 {c['num']} 章时间轴断裂")
            prev=z;pos=g['end']
            for token in text[last:z]:
                if stack and token==stack[-1]:stack.pop()
                elif token in pairs:stack.append(pairs[token])
                elif token=='"':stack.append(token)
            last=z
            final=i==len(gs)-1
            next_a=gs[i+1]['a'] if not final else c['end']
            line=text[a:z].rstrip()
            boundary=text[a+len(line):next_a]
            if not final and (g['kind'] in ('chapter','heading','break') or not line or
                '\n' not in boundary or boundary.strip() or line.endswith(('，',',','、','：',':','；',';'))):
                continue
            if stack and not (final and ix==len(chosen)-1):continue
            cut=source['end'] if final else cursor+pos+gs[i+1]['gap']//2
            points.append(dict(frame=cut,anchor=[c['num'],z],chapter=final,
                               label=f"{c['num']}章 {bisect_left(paras,z)}段",
                               tail=line.split('\n')[-1].strip()[-28:]))
        if pos!=frames:raise ValueError('音频长度与章节时间轴不匹配')
        cursor=source['end']
    return sources,points,watched

def divide(points,target,anchors=()):
    times=[p['frame'] for p in points]
    lookup={tuple(p['anchor']):p for p in points}
    cuts=[];start=0
    for anchor in anchors:
        p=lookup.get(tuple(anchor))
        if not p or p['frame']<=start:
            raise ValueError('旧段尾已改变。请勾选「重新分集」并预览。')
        cuts.append(p);start=p['frame']
    while start<times[-1]:
        goal=start+target
        if times[-1]<=goal+target//10:p=points[-1]
        else:
            k=bisect_left(times,goal)
            candidates=points[max(0,k-1):k+1]
            usable=[v for v in candidates if (v['frame']-start)*2>=target]
            p=min(usable,key=lambda v:(abs(v['frame']-goal),not v['chapter'],v['frame']))
        start=p['frame'];cuts.append(p)
    return cuts

def plan(folder,j,minutes=30,lo=1,hi=None,reset=False,by_count=False,copies=False):
    if not 1<=minutes<=600:raise ValueError('每集分钟数或章数请填 1 到 600 之间的整数')
    sources,points,watched=scan(folder,j,lo,hi)
    name=(f'{minutes}章 · ' if by_count else f'{minutes}分钟 · ')+('全书' if lo==1 and hi is None else f'{lo}至{hi or "末"}章')
    registry=folder/CACHE/(name+'.json')
    previous=ch.read(registry,{})
    target=minutes*60*RATE
    prev=previous.get('items',[])
    keep=[]
    if prev and not reset and not by_count:
        keep=[x['anchor'] for x in prev[:-1]]
        if sources[-1]['num']>previous['last'] and prev[-1]['frames']>=.9*target:
            keep.append(prev[-1]['anchor'])
    if by_count:
        ends={p['anchor'][0]:p for p in points if p['chapter']}
        cuts=[]
        for k in range(minutes,len(sources),minutes):
            cut=ends.get(sources[k-1]['num'])
            if not cut:raise ValueError('章末存在未闭合引语，请调整章数或使用按时长模式。')
            cuts.append(cut)
        cuts.append(points[-1])
    else:
        cuts=divide(points,target,keep)
    # 旧末章原本没有章间停顿。追加后把新停顿放进下一集，已发布整集的 PCM 不变。
    if prev and not reset:
        before_gap={tuple(v['anchor']) for v in prev if v.get('pre_gap')}
        if sources[-1]['num']>previous['last']:
            before_gap.add(tuple(prev[-1]['anchor']))
        for cut in cuts[:-1]:
            if cut['chapter'] and tuple(cut['anchor']) in before_gap:
                cut['frame']-=CHAPTER_GAP
                cut['pre_gap']=True
    start=0;idx=0;items=[]
    for i,p in enumerate(cuts):
        end=p['frame'];blocks=[]
        while idx<len(sources) and sources[idx]['start']<end:
            src=sources[idx]
            a=max(start,src['start'])-src['start']
            z=min(end,src['end'])-src['start']
            blocks.append((src,a,min(z,src['frames']),max(0,z-src['frames'])))
            if src['end']>end:break
            idx+=1
        frames=end-start
        if sum(z-a+gap for _,a,z,gap in blocks)!=frames:raise ValueError('分集帧数不连续')
        first=next(s['num'] for s,a,z,_ in blocks if z>a);last=blocks[-1][0]['num']
        span=f'第{first:03}章' if first==last else f'第{first:03}至{last:03}章'
        mark='章末' if p['chapter'] else '段尾'
        if i<len(keep):mark='固定边界'
        if not by_count and frames*10<9*target:mark+=' · 短尾' if end==points[-1]['frame'] else ' · 提前'
        if not by_count and frames*10>11*target:mark+=' · 超时'
        signature=digest([[s['path'].parent.name,watched[s['path']],a,z,gap] for s,a,z,gap in blocks])
        reusable=i<len(prev) and prev[i]['signature']==signature and re.fullmatch('[a-f0-9]{64}',prev[i]['key']) is not None and (folder/CACHE/(prev[i]['key']+'.mp3')).is_file()
        items.append(dict(pre_gap=p.get('pre_gap',False),start=start,frames=frames,anchor=p['anchor'],blocks=blocks,
            filename=f'第{i+1:04}集 {span}.mp3',mark=mark,tail=p['tail'],signature=signature,
            span=(cuts[i-1]['label']+'后' if i and not cuts[i-1]['chapter'] else f'{first}章起')+' → '+p['label'],
            reuse=reusable))
        start=end
    if copies:
        for src in sources:
            path=src['path'].with_suffix('.mp3')
            watched[path]=stamp(path)
    return dict(name=name,by_count=by_count,copies=copies,registry=registry,watched=watched,sources=sources,items=items,
                total=start,minutes=minutes,old=[s['num'] for s in sources if s['old']])

def export(folder,book,stop,note):
    cache=folder/CACHE;out=folder/OUT
    cache.mkdir(exist_ok=True);out.mkdir(exist_ok=True)
    token=uuid.uuid4().hex[:12]
    stage=cache/('发布中-'+token)
    stage.mkdir()
    def check():
        if stop():raise n.Stopped()
    def unchanged():
        check()
        for path,mark in book['watched'].items():
            if stamp(path)!=mark:raise ValueError('章节或项目已变化，请重新预览')
    exe=next((b.HOME/'runtime/ffmpeg/imageio_ffmpeg/binaries').glob('ffmpeg*.exe'))
    def blocks(item):
        for src,a,z,gap in item['blocks']:
            yield from pcm_blocks(src['path'],src['frames'],a,z,check)
            if gap:yield bytes(2*gap)
    total=book['total'];items=book['items']
    def encode(tmp,item,expected,progress):
        cmd=[str(exe),'-nostdin','-loglevel','error','-f','s16le','-ar','24000','-ac','1',
            '-i','pipe:0','-c:a','libmp3lame','-b:a','128k','-f','mp3',str(tmp)]
        h=hashlib.sha256()
        with subprocess.Popen(cmd,stdin=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW) as proc:
            try:
                done=0
                for data in blocks(item):
                    h.update(data)
                    proc.stdin.write(data)
                    done+=len(data)//2
                    progress(done)
                proc.stdin.close()
                while proc.poll() is None:
                    check()
                    time.sleep(.08)
                if h.hexdigest()!=expected:raise ValueError('编码期间章节音频已变化')
                if proc.returncode or done!=item['frames'] or tmp.stat().st_size<1:
                    raise RuntimeError('MP3 导出失败，已完成的集可续用')
            finally:
                if proc.poll() is None:proc.terminate()
    lines=[folder.name+'    '+book['name']+'    共 '+str(len(items))+' 集',
           '集名\t时长\t范围\t切点\t集内各章起点']
    records=[];hits=0
    old_items=ch.read(book['registry'],{}).get('items',[])
    tmp=cache/(token+'.partial')
    try:
        unchanged()
        for i,item in enumerate(items,1):
            check()
            msg=f"第 {i}/{len(items)} 集"
            note(msg+' · 核对音频',item['start'],total)
            # 按实际切片内容复用。局部重读后即使整章目录改变，其余集也无需再编码。
            def pcm_key():
                h=hashlib.sha256()
                for data in blocks(item):h.update(data)
                return digest(['mp3-128k-v1',h.hexdigest()]),h.hexdigest()
            old=old_items[i-1] if i<=len(old_items) else {}
            if item['reuse'] and item['signature']==old.get('signature'):
                key=old['key'];expected=None
            else:key,expected=pcm_key()
            path=cache/(key+'.mp3')
            meta=path.with_suffix('.json')
            try:record=ch.read(meta,{})
            except (ValueError,OSError):record={}
            if (path.is_file() and isinstance(record,dict) and record.get('frames')==item['frames'] and
                record.get('hash')==b.fingerprint(path)):
                hits+=1
            else:
                def progress(done):
                    note(msg+' · 编码 MP3',item['start']+done,total)
                if expected is None:
                    key,expected=pcm_key()
                    path=cache/(key+'.mp3');meta=path.with_suffix('.json')
                encode(tmp,item,expected,progress)
                check()
                tmp.replace(path)
                record=dict(frames=item['frames'],hash=b.fingerprint(path))
                write_json_atomic(meta,record)
            check()
            dest=stage/item['filename']
            shutil.copy2(path,dest)
            if b.fingerprint(dest)!=record['hash']:raise IOError('分集文件复制校验失败')
            chapters=[];offset=0
            for src,a,z,gap in item['blocks']:
                if a==z:
                    offset+=gap;continue
                chapters.append(clock(offset)+' '+src['title']+('（续）' if a else ''))
                offset+=z-a+gap
            lines.append('\t'.join([item['filename'],clock(item['frames']),item['span'],item['mark'],' / '.join(chapters)]))
            records.append(dict(key=key,pre_gap=item['pre_gap'],hash=record['hash'],**{k:item[k] for k in ('anchor','frames','filename','start','signature')}))
            note(msg+' · 完成',item['start']+item['frames'],total)
        if book.get('subs',True):
            from episode_subs import sidecars
            sidecars(folder,book,stage,stop)
        if book.get('copies'):
            single=stage/'单章'
            single.mkdir()
            for src in book['sources']:
                check()
                shutil.copy2(src['path'].with_suffix('.mp3'),single/f"第{src['num']:04}章.mp3")
        unchanged()
        write_text_atomic(stage/'集目.txt','\n'.join(lines)+'\n')
        # 先完整生成再发布。上次成品和未完成批次的编码缓存都保留。
        target=out/(book['name']+' · '+time.strftime('%Y%m%d-%H%M%S')+'-'+token[:4])
        stage.rename(target)
        write_json_atomic(book['registry'],dict(last=book['sources'][-1]['num'],items=records,output=target.name,subs=book.get('subs',True),copies=book.get('copies',False)))
        return target,hits
    finally:
        tmp.unlink(missing_ok=True)
        if stage.exists():
            single=stage/'单章'
            if single.is_dir():
                for x in single.glob('第*章.mp3'):x.unlink()
                single.rmdir()
            for x in stage.iterdir():
                if x.name=='集目.txt' or x.suffix in ('.mp3','.srt','.lrc'):x.unlink()
            stage.rmdir()

