"""4.2 保存独立参考音频和显示信息，共享库的原始键保持不动。"""
from pathlib import Path
import os,sys,hashlib,uuid,json,threading,subprocess,shutil,tempfile,base64
import native as n,book as b,voiceset,language_ref
from scriptbook import write_json_atomic
HERE=Path(__file__).resolve().parent
TEST='--check' in sys.argv
STORE=(b.HOME/'cache/qa' if TEST else b.HOME/'voices')/'assets'
STORE.mkdir(exist_ok=True,parents=True)
INDEX=STORE/'管理.json'
REF=STORE/'refs' if TEST else voiceset.REF
REF.mkdir(exist_ok=True)
if TEST:
    base_voices=n.voices
    def test_voices():
        v=base_voices()
        for p in REF.glob('*.name'):v[p.read_text('utf8')]=p.with_suffix('.json')
        return v
    n.voices=test_voices
    voiceset.worker.voices=test_voices
def require(condition,message):
    if not condition:raise ValueError(message)
def metadata():
    return json.loads(INDEX.read_text('utf-8-sig')) if INDEX.exists() else {}
def tidy(s):
    s=s.strip()
    require(0<len(s)<=60 and not any(ord(c)<32 for c in s),'请填写 1–60 字的名称')
    return s
def attach(items,bank):
    meta=metadata()
    for key,v in items.items():
        p=bank[key]
        d=meta.get(key,{})
        v.update(archived=bool(d.get('archived')),favorite=bool(d.get('favorite')),owned=False)
        if d.get('name'):v['name']=d['name']
        if d.get('game'):v['game']=d['game']
        if p.parent==REF and p.with_suffix('.lang').is_file():
            v['lang']=p.with_suffix('.lang').read_text('utf8').strip()
            raw=STORE/p.stem/'参考.wav'
            if raw.is_file():
                info=json.loads((raw.parent/'资产.json').read_text('utf8'))
                v.update(owned=True,desc='本地 ICL')
                if b.fingerprint(raw)==info['wav'] and b.fingerprint(p)==info['icl']:
                    v['src']['合成参考' if info['synthetic'] else '原声']=raw
                else:v['desc']='请核对参考文件'
    return items

def inspect(key):
    p=n.voices()[key];data=json.loads(p.read_text('utf-8-sig'))
    file=STORE/p.stem/'资产.json'
    info=json.loads(file.read_text('utf8')) if file.is_file() else {}
    return dict(text=data.get('reference_text',''),dimensions=len(data.get('speaker_embedding',[])),
        tokens=len(data.get('reference_token_ids',[])),codes=bool(data.get('reference_codes',{}).get('codes')),
        source=info.get('source',''),digest=b.fingerprint(p)[:12])

sample=None
def prepare(d,app):
    global sample
    if d.get('record'):
        audio=base64.b64decode(d['record'],validate=True)
        require(len(audio)<6000000 and audio[:4]==b'\x1aE\xdf\xa3','录音数据无效')
        p=HERE/'麦克风.webm';p.write_bytes(audio)
    else:
        p=Path(d['path'])
        require(p.is_absolute() and p.is_file() and p.suffix.lower() in ('.wav','.mp3','.m4a','.flac','.ogg','.opus','.aac','.webm','.wma'),'请选择本机音频文件')
    start=float(d.get('start',0));seconds=float(d.get('seconds',30))
    require(0<=start<=86400 and 2<=seconds<=30,'起点须非负，选段长度为 2–30 秒')
    stage=HERE/('参考预览-'+uuid.uuid4().hex+'.wav')
    exe=next((b.HOME/'runtime/ffmpeg/imageio_ffmpeg/binaries').glob('ffmpeg*.exe'))
    try:
        subprocess.run([str(exe),'-nostdin','-v','error','-protocol_whitelist','file,pipe','-ss',str(start),'-i',str(p),'-t',str(seconds),'-vn','-ac','1','-ar','24000','-c:a','pcm_s16le',str(stage)],check=True,timeout=40,creationflags=subprocess.CREATE_NO_WINDOW)
        require(2<=b.frames(stage)/24000<=30,'录音不足 2 秒或选段超出文件范围')
        wav=app.sound(stage)
        sample=dict(source=p.name,start=start,seconds=wav['duration'],wav=b.fingerprint(stage),token=wav['file'])
        return dict(wav,source=p.name)
    finally:
        stage.unlink(missing_ok=True)
        if d.get('record'):p.unlink(missing_ok=True)
def clone(d,app):
    key=tidy(d['game'])+' · '+tidy(d['name'])
    text=d['text'].strip()
    require(sample and d['token']==sample['token'],'请重新试听当前选段')
    require(text and len(text)<=1200 and b.spoken_text(text) and text not in (key,d['name']),'请填写该选段的原语言逐字稿')
    require(d['lang'] in n.LANGS,'请选择原语言')
    src=app.media/sample['token']
    require(b.fingerprint(src)==sample['wav'],'参考音频已变化')
    digest=hashlib.sha256((sample['wav']+'\n'+text).encode()).hexdigest()
    target=REF/(digest+'.json')
    require(key not in n.voices() and key not in metadata(),'已存在同名音色，请更换名称')
    require(not target.exists() and not (STORE/digest).exists(),'这段录音和逐字稿已入库，请直接复用')
    with tempfile.TemporaryDirectory(dir=b.HOME,prefix="icl-") as temp:
        stage=Path(temp)
        app.job.update(msg='加载 Q8 模型，提取完整 ICL',i=.2)
        # 使用原 Session.extract，在隔离暂存目录校验后再发布 .name。
        old=voiceset.REF
        engine=voiceset.Session()
        try:
            voiceset.REF=stage
            prompt=engine.extract(src,text,key)
        finally:
            voiceset.REF=old
            engine.close()
        require(prompt.name==target.name,'参考指纹不匹配')
        app.job.update(msg='校验音频与 ICL',i=.85)
        asset=stage/'asset';asset.mkdir()
        shutil.copyfile(src,asset/'参考.wav')
        write_json_atomic(asset/'资产.json',dict(source=sample['source'],start=sample['start'],seconds=sample['seconds'],wav=sample['wav'],icl=b.fingerprint(prompt),text=text,lang=d['lang'],id=key,synthetic=d['synthetic']))
        prompt.with_suffix('.lang').write_text(d['lang'],'utf8')
        meta=metadata()
        meta[key]=dict(name=d['name'].strip(),game=d['game'].strip())
        published=[]
        try:
            for f,dest in [(asset,STORE/digest),(prompt,target),(prompt.with_suffix('.lang'),target.with_suffix('.lang')),(prompt.with_suffix('.name'),target.with_suffix('.name'))]:
                f.rename(dest);published.append((dest,f))
            write_json_atomic(INDEX,meta)
        except Exception:
            for dest,f in reversed(published):dest.rename(f)
            raise
    return key
def run(d,app):
    try:
        with voiceset.exclusive():
            if d['action']=='clone':
                key=clone(d,app)
            else:
                key=d['id'];p=n.voices()[key];lang=d['lang']
                require(lang in language_ref.LINES,'无效语言')
                require(lang not in app.bank[key]['src'],'已有适配样音')
                engine=voiceset.Session()
                try:
                    engine.adapted(p,lang,app.stop.is_set,lambda msg:app.job.update(msg=msg,i=.5))
                finally:engine.close()
        app.job.update(state='ok',msg='已保存到音色库',voice=key,i=1)
    except Exception as e:
        import traceback
        traceback.print_exc()
        app.job.update(state='error',msg=str(e)[:240] or type(e).__name__)
def handle(cmd,d,app):
    if cmd=='info':return inspect(d['id'])
    if cmd=='manage':
        key=d['id'];require(key in app.bank,'请刷新音色库')
        meta=metadata()
        item=meta.setdefault(key,{})
        if 'name' in d:item.update(name=tidy(d['name']),game=tidy(d['game']))
        for k in ('favorite','archived'):
            if k in d:item[k]=bool(d[k])
        write_json_atomic(INDEX,meta)
        app.bank=app.library();return app.portraits()
    if cmd=='folder':
        p=n.voices()[d['id']]
        dest=STORE/p.stem
        os.startfile(str(dest if dest.is_dir() else p.parent))
        return True
    require(app.job.get('state')!='busy','请等队列空闲后再操作')
    if cmd=='prepare':return prepare(d,app)
    if cmd=='start':
        require(d['action'] in ('clone','adapt'),'无效任务')
        app.stop.clear()
        app.job=dict(asset=True,state='busy',name=d.get('name') or d.get('id'),msg='正在准备',action=d['action'],i=0,total=1)
        threading.Thread(target=run,args=(d,app),daemon=False).start()
        return dict(app.job)
    raise ValueError('未知操作')

