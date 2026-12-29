"""单句柄 ICL 条件切换。通过公开 Chunk 回调做旁路记录。"""
import re,os,ctypes as c,time,json,subprocess,wave,hashlib,msvcrt
from pathlib import Path
from contextlib import contextmanager
import native as n, book as b,quality,worker
from huashuo.workdir import write_json_atomic

HERE=Path(__file__).resolve().parent
REF=n.PRESETS/'refs'
def voices():
    return n.voices()


@contextmanager
def exclusive():
    with (b.HOME/'engine.lock').open('a+b') as f:
        try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:raise RuntimeError('另一项推理正在运行，请稍后重试。') from None
        yield

def duration_text(text):
    # 极短台词的连续停顿不保证会发声。只用可朗读内容做短音检测。
    if sum(c.isalnum() for c in text)<=6 and re.search(r'[….。！？!?—]{2,}',text):
        return re.sub(r'[….。！？!?—]{2,}', '', text)
    return text

class Session:
    def __init__(self):
        free=worker.gpu_free()
        if free is not None and free<3700:raise RuntimeError('显存不足，请先释放其他 GPU 任务。')
        self.e=n.Engine(None,'中文','adapt')
        self.records=[]
        self.previous=None
        print('LOAD',self.e.backend,'single handle',flush=True)
    def close(self):self.e.close()
    def extract(self,path,text,name):
        if not text.strip() or not name.strip() or text.strip()==name.strip():raise ValueError('请填写独立的风格名与原语言逐字稿')
        key=hashlib.sha256((b.fingerprint(path)+'\n'+text).encode()).hexdigest()
        target=REF/(key+'.json')
        if target.is_file() and target.with_suffix('.name').is_file():return target
        if '本地 · '+name in voices():raise ValueError('音色名已使用，请换名')
        exe=next((b.HOME/'runtime/ffmpeg/imageio_ffmpeg/binaries').glob('ffmpeg*.exe'))
        wav=target.with_suffix('.wav')
        tmp=target.with_suffix('.tmp')
        try:
            subprocess.run([str(exe),'-nostdin','-v','error','-y','-i',str(path),'-ac','1','-ar','24000','-c:a','pcm_s16le',str(wav)],check=True,creationflags=subprocess.CREATE_NO_WINDOW)
            if not 2<=b.frames(wav)/24000<=30:raise ValueError('参考录音需在 2 到 30 秒内')
            if not self.e.extract(self.e.ctx,os.fsencode(wav),text.encode(),os.fsencode(tmp)):raise RuntimeError('ICL 提取失败')
            data=json.loads(tmp.read_text('utf-8-sig'))
            if not data.get('reference_token_ids') or not data.get('reference_codes',{}).get('codes') or len(data['speaker_embedding'])!=2048:raise RuntimeError('ICL 不完整')
            tmp.replace(target)
            target.with_suffix('.name').write_text(name,'utf8')
            return target
        finally:
            tmp.unlink(missing_ok=True)
            wav.unlink(missing_ok=True)
    def adapted(self,path,lang,stop,note):
        from language_ref import prepare,LINES
        import json
        key=hashlib.sha256((b.fingerprint(path)+lang+LINES[lang]+n.MODEL+n.DECODER).encode()).hexdigest()
        root=b.HOME/'cache/adapt'/key
        root.mkdir(exist_ok=True,parents=True)
        if not hasattr(self,'prepared'):self.prepared={}
        if key not in self.prepared:
            self.e.lang=n.LANGS[lang]
            self.e.sampling=quality.DEFAULT.copy()
            job=json.loads((root/'task.json').read_text('utf8')) if (root/'task.json').exists() else dict(lang=lang)
            prepare(self.e,root,job,path,note,stop)
            self.prepared[key]=Path(os.fsdecode(self.e.prompt))
        return self.prepared[key]
    def render(self,text,path,lang,sampling,stop,live=None):
        start=time.perf_counter()
        e=self.e
        e.prompt=os.fsencode(path)
        e.lang=n.LANGS[lang]
        e.sampling=quality.params(sampling)
        events=[]
        raw=text.strip().encode()
        def trace(ctx,line,prompt,stream,cb,user):
            @n.CALL
            def sample(ptr,data):
                h=ptr.contents
                events.append([h.start_sample,h.end_sample,h.start_text_byte,h.end_text_byte,h.text_alignment_kind,round(h.confidence,4)])
                return cb(ptr,data)
            return e.icl(ctx,line,prompt,stream,sample,user)
        e.speak=trace
        first=[]
        try:
            pcm=e.render(text,b.estimate(duration_text(text),lang),lambda s:first.append(time.perf_counter()-start),stop,live)
        finally:e.speak=e.icl
        dt=time.perf_counter()-start
        rec=dict(seconds=len(pcm)/48000,elapsed=dt,first=first[0],switched=self.previous is not None and self.previous!=path,
                 utf8=len(raw),chunks=events,edges=e.last_edges,voice=path.stem)
        self.records.append(rec)
        self.previous=path
        return pcm,rec

