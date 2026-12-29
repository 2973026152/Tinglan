"""听澜桌面视图与现有 3.3 数据、作业之间的本地桥。"""
import sys,os,json,wave,uuid,threading,hashlib,re,traceback,shutil,copy
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
os.chdir(ROOT)
sys.path[:0]=[str(HERE),str(ROOT),str(HERE/'ensemble')]
os.environ.update(TEMP=str(HERE),TMP=str(HERE),TINGLAN33='1',CUDA_CACHE_PATH=str(ROOT/'cache/cuda'),PYTHONUTF8='1')
out=os.fdopen(os.dup(1),'w',encoding='utf-8',newline='\n')
os.dup2(2,1)
sys.stdout=sys.stderr
import numpy as np
import native as n,book as b,language_ref as lr
import scriptbook as s,chapters as ch,chapter_repair as cr,repair,produce,episodes,episode_subs,export_jobs,quick,attribution
from voiceset import exclusive
from collections import Counter
def read(p,d=None):
    try:return json.loads(p.read_text('utf-8-sig'))
    except (ValueError,OSError):return d
def check(b,msg):
    if not b:raise ValueError(msg)
def fingerprint(p):return b.fingerprint(p)
def safe(p,root):
    p=p.resolve()
    check(p.is_relative_to(root.resolve()),'文件位置超出范围')
    return p
media=ROOT/'cache/preview'
media.mkdir(exist_ok=True)
def clean():
    for path in media.iterdir():
        if re.fullmatch(r'[a-f0-9]{32}\.(wav|mp3)',path.name):
            try:path.unlink()
            except OSError:pass
clean()
links={}
def link(path):
    path=path.resolve()
    check(path.is_file() and path.suffix.lower() in ('.wav','.mp3'),'找不到录音文件')
    k=(str(path),path.stat().st_mtime_ns,path.stat().st_size)
    if k not in links:
        dest=media/(uuid.uuid4().hex+path.suffix.lower())
        try:os.link(path,dest)
        except OSError:shutil.copyfile(path,dest)
        links[k]=dest.name
    return links[k]
def sound(path,mp3=None):
    # 每个峰值来自同一母带。分块扫描，长章节不一次读入内存。
    with wave.open(str(path),'rb') as f:
        rate=f.getframerate();frames=f.getnframes();nc=f.getnchannels()
        check(frames>0 and f.getsampwidth()==2,'音频不是有效的 16 位 PCM')
        step=max(1,(frames+3599)//3600)
        peaks=[]
        while f.tell()<frames:
            x=np.frombuffer(f.readframes(step*128),'<i2')
            if not x.size:break
            k=step*nc
            if x.size%k:x=np.pad(x,(0,k-x.size%k))
            peaks.extend(np.sqrt(np.mean(x.reshape(-1,k).astype('f')**2,axis=1)).astype(int).tolist())
        check(f.tell()==frames,'录音文件不完整')
    return dict(file=link(path),duration=frames/rate,wave=peaks)
import voice_assets
def library():
    bank=n.voices()
    items={}
    for key,p in bank.items():
        game,_,name=key.partition(' · ')
        name=name or game
        lang='待核实';desc='';tile=-1;src={}
        fp=fingerprint(p)
        for la,line in lr.LINES.items():
            h=hashlib.sha256((fp+la+line+n.MODEL+n.DECODER).encode()).hexdigest()
            d=ROOT/'cache/adapt'/h
            if not d.is_dir():continue
            wav=d/'目标语参考.wav';ref=d/'目标语参考.json'
            meta=read(d/'task.json',{});prompt=read(ref,{})
            if (wav.is_file() and prompt and meta.get('lang')==la and meta.get('adapt_hash')==fingerprint(ref)
                and prompt.get('speaker_embedding')==n.speaker(p) and prompt.get('reference_token_ids')
                and prompt.get('reference_codes',{}).get('codes') and prompt.get('reference_text')==line):
                src[la]=wav
        items[key]=dict(id=key,game=game,name=name,tile=tile,lang=lang,desc=desc,src=src)
    return voice_assets.attach(items,bank)
bank=library()
def portraits():
    import base64
    res=[]
    for k,v in bank.items():
        p=ROOT/'voices/头像'/(hashlib.sha256(k.encode()).hexdigest()+'.png')
        data=base64.b64encode(p.read_bytes()).decode() if p.is_file() else ''
        res.append(dict(v,src=list(v['src']),custom=data))
    return sorted(res,key=lambda v:(v['tile']<0,v['tile'],v['desc']))
def projects():
    return sorted((x.parent.name for x in s.ROOT.glob('*/project.json') if not x.parent.is_symlink() and (x.parent/'source.txt').is_file()),key=lambda a:(s.ROOT/a/'project.json').stat().st_mtime,reverse=True)
def project(name):
    check(name in projects(),'请从项目库重新选择')
    return safe(s.ROOT/name,s.ROOT)
def snapshot(folder,j=None):
    j=j or s.load(folder)
    rows=ch.catalog(folder,j)
    counts=Counter(u['role'] for u in j['units'] if not u['skip'])
    return dict(pending=flow.pending(j,rows),effects=quality.effects(j.get('effects')),name=folder.name,canRestore=bool(j.get('append_parent')),rev=s.digest(j),marks=read(folder/'复听标记4.json',[]),
        roles=[dict(id=k,name=v['name'],voice=v['voice'],lang=v['lang'],speed=v['speed'],styles=list(v['styles'].values()),effects=v.get('effects'),chapters=[c['num'] for c in rows if k in c['roles']],count=counts[k]) for k,v in j['cast'].items()],
        chapters=[dict(title=c['title'],state=ch.summary(c),err=c['reason'] or c['record'].get('error',''),duration=c['record'].get('frames',0)/24000,num=c['num'],key=c['key']) for c in rows])
def getrow(folder,d):
    j=s.load(folder);rows=ch.catalog(folder,j);c=rows[int(d['chapter'])-1]
    check(c['num']==d['chapter'] and c['key']==d['key'],'章节状态已更新，请刷新')
    return j,c
def script(folder,d):
    j,c=getrow(folder,d)
    units={u['id']:u for u in c['units']}
    done=ch.summary(c)=='完成'
    if done:
        _,directory,groups=cr.base(folder,j,c)
        safe(directory,folder/ch.OUT)
    else:
        groups=[dict(a=u['a'],z=u['b'],role=u['role'],ids=[u['id']],emotion=u['emotion']) for u in units.values()]
    def line(g):
        u=units[g['ids'][0]];r=j['cast'].get(g['role'],{})
        return dict(id=u['id'],ids=g['ids'],text=j['text'][g['a']:g['z']],role=g['role'],name=r.get('name','待确认'),
            voice=g.get('voice',r.get('voice','')),emotion=g['emotion'],kind=u['kind'],skip=bool(u['skip']),
            issues=len(g.get('issues',[])),review=u['review'] or u['role']=='unknown',
            start=g.get('start',0)/24000,end=g.get('end',0)/24000)
    return dict(lines=[line(g) for g in groups],done=done,revert=bool(done and (directory/'repair.json').exists()))
def save_changes(folder,d):
    with exclusive():
        j=s.load(folder)
        check(s.digest(j)==d['rev'],'项目已经改变，请刷新后重试')
        r=d.get('role',j['view'])
        if 'globalFX' in d:j['effects']=quality.effects(d['globalFX'])
        if d.get('new'):
            name=d['new'].strip()
            check(name and len(name)<60 and all(x['name']!=name for x in j['cast'].values()),'角色名为空或已存在')
            r='R'+uuid.uuid4().hex[:8];j['cast'][r]=s.role(name)
        check(r in j['cast'],'请选择角色')
        if 'voice' in d:
            check(d['voice'] in bank,'音色已不存在')
            v=j['cast'][r];v['lang']=d['lang'];check(v['lang'] in lr.LINES,'语言不支持')
            quick.choose(v,d['voice'])
            if bank[d['voice']]['lang'] in lr.LINES:v['mode']='直接 ICL' if bank[d['voice']]['lang']==v['lang'] else '目标语适配'
        if 'speed' in d:
            check(type(d['speed'])==int and 5<=d['speed']<=100,'倍速须在 0.25–5 之间')
            j['cast'][r]['speed']=d['speed']
        if 'roleFX' in d:
            if d['roleFX'] is None:j['cast'][r].pop('effects',None)
            else:j['cast'][r]['effects']=quality.effects(d['roleFX'])
        if 'ids' in d:
            ids=set(d['ids']);check(ids and ids.issubset({x['id'] for x in j['units']}),'原文单元已变化')
            for u in j['units']:
                if u['id'] in ids:
                    u.update(role=r,review=False,lock=True,emotion=d.get('emotion','默认')[:32] or '默认')
        backup=folder/'4.0编辑历史';backup.mkdir(exist_ok=True)
        shutil.copyfile(folder/'project.json',backup/(uuid.uuid4().hex+'.json'))
        j['revision']+=1;s.save(folder,j)
        if d.get('defaultFX') and 'globalFX' in d:s.write_json_atomic(ROOT/'config/新书后期.json',j['effects'])
    return snapshot(folder)

job={}
stop=threading.Event()
take=None
def options(d):
    val=int(d.get('minutes',30));check(1<=val<=600,'分集范围为 1–600 分钟')
    exp=d['outputs']
    return dict(chapters=bool(exp[0]),book=bool(exp[1]),minutes=val if exp[2] else 0)
def task(folder,d):
    global take
    action=d['action']
    def note(msg,i=0,total=1,*args,**kw):
        job.update(msg=str(msg),i=i,total=max(1,total))
        if action=='produce' and job.get('pos')!=int(i):
            job['pos']=int(i)
            state=ch.read(folder/ch.STATE,{})
            job['progress']=[(state.get(c['key'],{}).get('state',''),state.get(c['key'],{}).get('error','')) for c in rows]
    try:
        if action=='align':return advanced.align(folder,d,job)
        with exclusive():
            j=s.load(folder)
            check(d['rev']==s.digest(j),'项目已改变，请先刷新')
            rows=ch.catalog(folder,j)
            if action in ('produce','export','subs'):
                opts=options(d);start,end=d['range'] if action=='produce' else [1,len(rows)]
                check(1<=start<=end<=len(rows),'起止章节无效')
                if action=='produce' and d.get('keys')!=None:
                    check(d['keys']==[row['key'] for row in rows],'音色或章节已变化，请刷新制作范围')
                chosen=rows[start-1:end]
                req=ch.request(j,rows,set(range(start,end+1)))
                if action=='subs':
                    plan=episodes.plan(folder,j,int(d['minutes']),by_count=d['byCount'])
                    target,_=episode_subs.supplement(folder,plan,stop.is_set,note)
                else:
                    req.update(exports=opts,sync_episodes=True)
                    if action=='produce':
                        target=ch.run(folder,j,req,stop.is_set,note,produce.make)
                        now=ch.catalog(folder,s.load(folder))[start-1:end]
                        bad=[c for c in now if ch.summary(c)!='完成']
                        if bad:raise ValueError('未完成章节 '+ '、'.join(str(r['num']) for r in bad)+'，请进入队列查看')
                    if action=='export' or (action=='produce' and (opts['book'] or opts['minutes'])):
                        check(any(opts.values()),'请至少选择一个导出项目')
                        check(start==1 and end==len(rows),'整书导出需选择完整范围')
                        by=d['byCount'] and opts['minutes']
                        if by:opts['minutes']=0
                        if any(opts.values()):target=export_jobs.execute(folder,j,req,stop.is_set,note)
                        if by:
                            plan=episodes.plan(folder,j,int(by),by_count=True)
                            target,_=episodes.export(folder,plan,stop.is_set,note)
            elif action=='revert':
                c=rows[d['chapter']-1];cr.revert(folder,j,c);target=folder/ch.OUT
                episode_subs.refresh(folder,s.load(folder),stop.is_set,note)
            elif action in ('retake','replace'):
                if action=='retake':
                    c=rows[d['chapter']-1];ref,_,groups=cr.base(folder,j,c);ix=int(d['index'])
                    check(c['key']==d['key'] and groups[ix]['ids']==d['ids'],'选段已变化')
                    req=dict(action=action,base=ref,index=ix,group=s.digest(groups[ix]),take=uuid.uuid4().hex)
                    take=None
                else:
                    check(take and take[0]==folder,'请先生成候选版本')
                    req=dict(take[1],action='replace')
                target=repair.execute(folder,req,stop.is_set,note,produce.make,produce.publish)
                take=(folder,req) if action=='retake' else None
            else:raise ValueError('不支持的任务')
            job.update(state='ok',msg='完成',i=1,total=1,path=str(target),outcome=action)
    except n.Stopped:job.update(state='stop',msg='已停止，保留已完成缓存')
    except Exception as ex:
        traceback.print_exc()
        job.update(state='error',msg=str(ex)[:240] or type(ex).__name__)
import single,advanced,flow,quality
def call(cmd,d):
    global bank,job
    if cmd.startswith('asset.'):return voice_assets.handle(cmd[6:],d,sys.modules[__name__])
    if cmd.startswith('solo.'):return single.handle(cmd[5:],d,sys.modules[__name__])
    if cmd=='library45':return flow.manage(sys.modules[__name__],d)
    if cmd=='init':
        names=projects();pref=read(ROOT/'config/最近项目.json',{})
        name=pref.get('name')
        if name not in names:name=names[0] if names else ''
        return dict(bank=portraits(),names=names,langs=list(lr.LINES),selected=name)
    if cmd=='voices':
        bank=library();return portraits()
    if cmd=='voice':
        v=bank[d['id']];source=v['src'].get(d['type'])
        check(source,'没有对应的真实音频')
        return sound(source)
    if cmd=='portrait':
        k=d['id'];check(k in bank,'请选择有效音色')
        f=ROOT/'voices/头像'/(hashlib.sha256(k.encode()).hexdigest()+'.png')
        if d.get('reset'):f.unlink(missing_ok=True)
        else:
            import base64
            data=base64.b64decode(d['data'],validate=True)
            check(len(data)<1500000 and data.startswith(b'\x89PNG\r\n\x1a\n'),'请选择 PNG 图片')
            f.write_bytes(data)
        return portraits()
    if cmd=='status':
        return dict(job)
    if cmd=='stop':
        stop.set();return True
    if cmd=='new':
        check(job.get('state')!='busy','制作期间暂不能切换项目')
        title=d['title'].strip();t=d['text']
        check(t.strip(),'正文为空')
        j=quick.fresh(t);attribution.local(j);j['chapter_qc']=True
        if (ROOT/'config/新书后期.json').exists():j['effects']=quality.effects(read(ROOT/'config/新书后期.json',{}))
        folder=b.named_folder(s.ROOT,title);s.create(folder,j)
        return projects()
    folder=project(d['name'])
    if cmd=='folder':
        if d.get('result') and job.get('path') and job.get('name')==folder.name:
            f=safe(Path(job['path']),folder)
            folder=f if f.is_dir() else f.parent
        os.startfile(str(folder));return True
    if cmd=='inspect45':return dict(rev=s.digest(s.load(folder)))
    if cmd=='open':
        data=snapshot(folder)
        s.write_json_atomic(ROOT/'config/最近项目.json',dict(name=folder.name))
        return data
    if cmd=='script':return script(folder,d)
    if cmd=='audio':
        j,c=getrow(folder,d)
        _,directory,groups=cr.base(folder,j,c)
        return sound(safe(directory/'完整配音.wav',folder/ch.OUT))
    if cmd=='candidate':
        check(take and take[0]==folder,'没有对应候选')
        return sound(repair.sample(folder,take[1]['take']))
    if cmd=='mark':
        path=folder/'复听标记4.json';marks=read(path,[])
        item=dict(id=d['id'],chapter=d['chapter'],text=d['text'][:100])
        if any(x['id']==item['id'] for x in marks):marks=[x for x in marks if x['id']!=item['id']]
        else:marks.append(item)
        s.write_json_atomic(path,marks);return marks
    if cmd=='preview':
        opts=options(d);j=s.load(folder)
        plan=episodes.plan(folder,j,int(d['minutes']),by_count=d['byCount'])
        return [[v['filename'],v['frames']/24000,v['mark']] for v in plan['items']]
    check(job.get('state')!='busy','请等当前任务结束或停止后再修改')
    if cmd=='quick45':return flow.quickcopy(sys.modules[__name__],folder,d)
    if cmd=='advanced':return advanced.handle(folder,d)
    if cmd=='edit':return save_changes(folder,d)
    if cmd=='start':
        if d['action']=='produce' and (d['outputs'][1] or d['outputs'][2]):
            check(d['range']==[1,len(ch.catalog(folder,s.load(folder)))],'部分章节续跑时请取消整书与分集导出')
        stop.clear()
        job=dict(state='busy',name=folder.name,msg='正在准备',i=0,total=1,action=d['action'],chapter=d.get('chapter',1),index=d.get('index',0))
        threading.Thread(target=task,args=(folder,d),daemon=False).start()
        return job
    raise ValueError('未知操作')
if __name__=='__main__':
    try:
        for line in sys.stdin:
            req={}
            try:
                req=json.loads(line);ret={'data':call(req['cmd'],req.get('d',{}))}
            except Exception as e:
                traceback.print_exc();ret={'error':str(e)[:320] or type(e).__name__}
            print(json.dumps(dict(ret,id=req.get('id')),ensure_ascii=True),file=out,flush=True)
    finally:
        stop.set()
        single.silence()
        clean()




