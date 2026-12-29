"""4.1 单角色适配层。任务读写、分段、推理和修音仍由 1.6 负责。"""
import json, os, re, time, uuid, threading, shutil, traceback
from pathlib import Path
import numpy as np
import quality as q, book as b, native as n, worker, monitor, audition
from tune_panel import BASE,NOVEL,GENTLE,FOCUSED
from voiceset import exclusive
from scriptbook import write_json_atomic

HERE=Path(__file__).resolve().parent
USER=b.HOME/'config/声音预设.json'
PREF=b.HOME/'config'/'声音设置.json'
LAST=b.HOME/'config'/'单角色记录.json'
if '--check' in os.sys.argv:
    test=HERE/'构建'/'隔离验收'
    test.mkdir(exist_ok=True)
    if USER.exists() and not (test/USER.name).exists():shutil.copyfile(USER,test/USER.name)
    USER,PREF,LAST=test/USER.name,test/PREF.name,test/LAST.name
def check(ok,msg):
    if not ok:raise ValueError(msg)
def read(p,default):
    return json.loads(p.read_text('utf-8-sig')) if p.is_file() else default
def normalized(v):
    return dict(sampling=q.params(v.get('sampling')),effects=q.effects(v.get('effects')))
BUILT={BASE:normalized({}),NOVEL:normalized(dict(sampling=dict(temperature=.70,top_p=.80,top_k=25,penalty=1.08),effects=dict.fromkeys(q.FX,True))),
       GENTLE:normalized(dict(sampling={'temperature':.85},effects={'seams':True,'deess':True})),
       FOCUSED:normalized(dict(sampling=q.FOCUSED))}
def catalog():
    user=read(USER,{})
    check(isinstance(user,dict),'声音预设格式错误，未写入')
    return user
def configuration():
    user=catalog()
    opts=read(PREF,dict(name=BASE,**BUILT[BASE]))
    applied=normalized(opts);name=opts.get('name','')
    presets={**BUILT,**{k:normalized(v) for k,v in user.items() if k not in BUILT}}
    if presets.get(name)!=applied:name=''
    return dict(options=applied,name=name,presets=presets,builtin=list(BUILT),fx=q.FX,fields=q.FIELDS,modes=n.MODES)
def preset(d):
    cfg=configuration()
    user=catalog();op=d['op'];old=d.get('old','');new=d.get('new','').strip()
    applied=cfg['options'];name=cfg['name']
    if op=='apply':
        applied=normalized(d)
        name=old if cfg['presets'].get(old)==applied else ''
    else:
        check(op in ('add','rename','delete','overwrite'),'无效的预设操作')
        if op!='add':
            check(old in user and old not in BUILT,'内置预设受保护或预设已不存在')
            check(normalized(user[old])==d['previous'],'预设已被修改，请重新打开设置')
        if op in ('add','rename'):
            check(0<len(new)<=48 and new not in user and new not in BUILT and new not in ('自定义','__proto__'),'名称为空、过长或已存在')
        if op=='add':user[new]=normalized(d)
        if op=='rename':
            user[new]=user.pop(old)
            if name==old:name=new
        if op=='delete':
            user.pop(old)
            if name==old:name=''
        if op=='overwrite':
            user[old]={**user[old],**normalized(d)}
            if name==old and normalized(d)!=applied:name=''
        if USER.exists() and not (PREF.parent/'声音预设.迁移前.json').exists():shutil.copyfile(USER,PREF.parent/'声音预设.迁移前.json')
        write_json_atomic(USER,user)
    write_json_atomic(PREF,dict(name=name,**applied))
    return configuration()

def folder_of(path):
    folder=Path(path)
    check(folder.is_absolute(),'请填写完整目录')
    return b.safe_dir(folder)
def tasks(base):
    root=folder_of(base)
    return [str(p.parent) for p in sorted(root.glob('*/task.json'),key=lambda p:p.stat().st_mtime,reverse=True) if (p.parent/'原文.txt').exists()]
def history():
    return read(LAST,dict(base=str(b.DEFAULT)))
def spec(d):
    voice=d['voice'];lang=d['lang'];choice=d['choice']
    check(lang in n.LANGS and voice in n.voices() and choice in n.MODES.values(),'请确认音色、语言与克隆模式')
    return dict(voice=voice,lang=lang,choice=choice)
def parts(j,folder=None):
    def part(p):
        ready=bool(folder and b.ready(folder,p))
        return dict(a=p['a'],z=p['b'],seconds=p['frames']/n.RATE if ready else b.estimate(j['text'][p['a']:p['b']],j['lang']),
                    ready=ready,clips=[[x,y] for x,y,_ in p.get('clips',[])] if ready else [])
    return list(map(part,j['parts']))
def load(path):
    f=folder_of(path)
    check((f/'原文.txt').exists() and (f/'task.json').exists(),'请选择包含 task.json 的单角色作品目录')
    j=b.read(f)
    check((f/'原文.txt').read_bytes().decode('utf8')==j['text'],'原文与任务快照不一致，请核对作品目录')
    return f,j
def speed(f,j):
    step=j.get('speed_step')
    if step is None:
        last=read(f/'status.json',{}) or {}
        output=Path(last.get('file',''))
        if last.get('state')=='ok' and output.parent==f and output.is_file():
            m=re.fullmatch(r'完整配音_.*?([01]\.\d\d)倍\.wav',output.name)
            if m:step=round(float(m[1])*20)
    return step if isinstance(step,int) and 16<=step<=24 else 20

def describe(f):
    f,j=load(f)
    data=dict(path=str(f),base=str(f.parent),name=f.name,text=j['text'],voice=j['voice'],lang=j['lang'],choice=j.get('choice',j.get('mode','icl')),
              mode=j.get('mode','icl'),step=speed(f,j),revision=j['revision'],parts=parts(j,f),options=normalized(j),
              preset=j.get('preset41',''),merged=j['merged']==j['revision'] and bool(b.frames(f/b.ORIGINAL)))
    return data
def create(d):
    info=spec(d);cfg=configuration()
    check(normalized(d)==cfg['options'],'默认参数已更新，请重新应用')
    f=b.named_folder(folder_of(d['base']),d['title'])
    text=d['text'];lang=info['lang'];voice=info['voice']
    step=int(d['step']);check(16<=step<=24,'语速无效')
    j=b.create(f,text,lang,voice,n.voices()[voice],b.plan(text,lang),info['choice'],cfg['options']['sampling'],cfg['options']['effects'])
    j.update(speed_step=step,guard=True,compact=False,preset41=cfg['name'])
    b.save(f,j)
    write_json_atomic(LAST,dict(base=str(f.parent),path=str(f)))
    return describe(f)

# 只在当前桌面进程内给 1.6 的监听缓冲应用音量，磁盘 PCM 保持不变。
silenced=threading.Event()
gain=1.
class PreviewDevice(monitor.Device):
    def send(self,data,end):
        if gain!=1:data=(np.frombuffer(data,'<i2')*gain).astype('<i2').tobytes()
        super().send(data,end)
monitor.Device=PreviewDevice
player=None
track=[]
offset=0
def silence():
    global player
    if player:player.pause()
    player=None
def live(d):
    global gain,offset,track
    p=player
    if d.get('close'):silenced.set()
    if not p:return None
    if 'gain' in d:gain=max(0,min(1,d['gain']))
    if d.get('close'):
        silence();return None
    if d.get('pause'):p.pause()
    if d.get('play') or 'at' in d or 'speed' in d:
        at=int(d['at']*n.RATE) if 'at' in d else p.pos
        speed=max(.75,min(2,d.get('speed',p.speed)))
        if d.get('play') or p.running:p.play(at,speed)
        else:p.pos=max(0,min(at,p.length));p.speed=speed
    length=p.length
    if length<offset:offset=0;track=[]
    if length>offset:
        with p.path.open('rb') as f:
            f.seek(offset*2);samples=np.frombuffer(f.read(min(length-offset,240000)*2),'<i2')
        count=len(samples)//1200
        if count:
            track.extend(np.max(abs(samples[:count*1200].astype('f').reshape(-1,1200)),axis=1).astype(int).tolist())
            offset+=count*1200
    step=max(1,(len(track)+2999)//3000)
    peak=track if step==1 else np.maximum.reduceat(np.asarray(track),np.arange(0,len(track),step)).tolist()
    return dict(t=p.pos/n.RATE,duration=length/n.RATE,wave=peak,playing=p.running,error=p.error,ended=p.ended)

results={}
ab=None
trial=None
def generate(job,d,stop):
    global ab,trial,player,offset,track,gain
    action=d['action']
    def note(msg,i=-1,f=0,*args,**kw):
        job['msg']=msg
        if i>=0:job.update(i=i+f if action=='run' else f,index=i)
    try:
        with exclusive():
            if action=='ab':
                req=dict(**spec(d),**normalized(d),text=d['text'])
                check(req['sampling']!=q.DEFAULT or any(req['effects'].values()),'B 与 A 完全一致，请先调整采样或后期')
                f=b.named_folder(b.HOME/'短句试听',time.strftime('%Y%m%d-%H%M%S'))
                f.mkdir(parents=True)
                write_json_atomic(f/'request.json',dict(req,action='audition'))
                note('同句对比 · 正在依次制作 A 和 B')
                result=audition.audition(f,req)
                write_json_atomic(f/'result.json',result)
                ab={k:Path(result[k]) for k in ['a','b','raw']}
                job.update(path=str(f),records=result['records'],voice=req['voice'],text=req['text'])
            else:
                f,j=load(d['path'])
                check(j['revision']==d['revision'],'任务版本已变化，请重新打开')
                opts=normalized(j)
                i=-1
                if action=='run':
                    job['total']=len(j['parts'])
                    check(any(not b.ready(f,p) for p in j['parts']),'所有段均已完成，可直接导出')
                if action=='redo':
                    i=int(d['index']);check(0<=i<len(j['parts']) and b.ready(f,j['parts'][i]),'请先生成该段')
                    if j['parts'][i].get('retry_sampling'):opts['sampling']=q.params(j['parts'][i]['retry_sampling'])
                if action=='trial':i=int(d['point'])
                if action=='accept':
                    check(trial and trial[0]==f,'未找到本任务的候选')
                    _,i,token=trial;opts['token']=token
                if action=='export':check(all(b.ready(f,p) for p in j['parts']),'还有未完成的段落，请先续跑')
                if action in ('run','redo','trial') and d.get('live'):
                    path=f/'试听.pcm'
                    path.write_bytes(b'')
                    offset=0;track=[];gain=d.get('gain',1)
                    player=monitor.Player(path,live=True)
                    if not silenced.is_set():player.play(0,d.get('speed',1))
                    else:silence()
                path=worker.run(f,action,i,speed(f,j),stop.is_set,note,opts)
                if action=='trial':trial=(f,i,path.name)
                if action=='accept':trial=None
                if path and path.is_file():results[f]=(b.read(f)['revision'],path)
                job.update(path=str(f),file=path.name if path else '')
        job.update(msg='已完成',i=job['total'],state='ok')
    except n.Stopped:job.update(state='stop',msg='已停止，已保存的片段可续用')
    except Exception as e:
        traceback.print_exc()
        job.update(state='error',msg=str(e) or type(e).__name__)
    finally:
        if player:player.done=True

def handle(cmd,d,bridge):
    if cmd=='config':
        return dict(**configuration(),history=history())
    if cmd=='preset':return preset(d)
    if cmd=='live':return live(d)
    if cmd=='list':return tasks(d['base'])
    if cmd=='plan':return parts(dict(parts=b.plan(d['text'],d['lang']),text=d['text'],lang=d['lang']))
    if cmd=='sound':
        kind=d['kind']
        if kind in ('a','raw','b'):
            check(ab,'请先生成同句对比')
            return bridge.sound(ab[kind])
        f,j=load(d['path'])
        if kind=='part':
            p=j['parts'][int(d['index'])];check(b.ready(f,p),'请先完成所选段');path=f/p['file']
        elif kind in ('A','B'):
            check(trial and trial[0]==f,'请先生成候选')
            path=f/'重读试听'/trial[2]/(kind+'.wav')
        else:
            check(j['merged']==j['revision'],'请先导出完整 WAV')
            path=f/b.ORIGINAL
            if kind=='final' and f in results and results[f][0]==j['revision']:path=results[f][1]
        return bridge.sound(path)
    if cmd=='folder':
        f,_=load(d['path']);os.startfile(str(f));return True
    check(bridge.job.get('state')!='busy','请等待当前制作结束')
    if cmd=='open':
        item=describe(d['path'])
        write_json_atomic(LAST,dict(base=item['base'],path=item['path']))
        return item
    if cmd=='create':return create(d)
    if cmd=='start':
        check(d['action'] in ('ab','run','redo','trial','accept','export'),'无效操作')
        silence()
        silenced.clear()
        bridge.stop.clear()
        bridge.job=dict(state='busy',single=True,name=d.get('title','短句试听'),action=d['action'],msg='准备中',i=0,total=1)
        threading.Thread(target=generate,args=(bridge.job,d,bridge.stop),daemon=False).start()
        return dict(bridge.job)
    raise ValueError('未知操作')

