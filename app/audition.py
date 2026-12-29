"""按需短句对照与 ICL 提取，共用工作台的单进程推理锁。"""
import sys, time, json, os, msvcrt, hashlib, wave, traceback, subprocess
from pathlib import Path
import book as b
from native import Engine, voices, LOCAL, RATE
from worker import gpu_free
import quality as q

def check_device():
    free=gpu_free()
    if free is not None and free<3700:
        raise RuntimeError('显存不足，请先关闭其他占用 GPU 的任务。')

def style(folder,req):
    audio=Path(req['audio'])
    text=req['transcript'].strip()
    name=req['label'].strip()
    if not text or not name or len(name)>36:
        raise ValueError('填写 1 至 36 字的风格名和录音的逐字稿。')
    with wave.open(str(audio),'rb') as w:
        if not 2<=w.getnframes()/w.getframerate()<=30:
            raise ValueError('请选取 2 至 30 秒单人清晰 WAV，建议 5 至 12 秒。')
    key=hashlib.sha256((b.fingerprint(audio)+'\n'+text+'\n1.7B-Q8_0-v1').encode()).hexdigest()
    LOCAL.mkdir(exist_ok=True)
    target=LOCAL/f'style-{key}.json'
    title=target.with_suffix('.name')
    if target.exists() and title.exists():
        return dict(voice='风格 · '+title.read_text('utf8'),cached=True)
    if '风格 · '+name in voices():
        raise ValueError('风格名称已存在，请换一个名称。')
    check_device()
    wav=LOCAL/(key+'.wav')
    tmp=LOCAL/(key+'.tmp.json')
    exe=next((b.HOME/'runtime/ffmpeg/imageio_ffmpeg/binaries').glob('ffmpeg*.exe'))
    try:
        subprocess.run([str(exe),'-v','error','-nostdin','-y','-i',str(audio),'-ac','1','-ar','24000','-c:a','pcm_s16le',str(wav)],
                       creationflags=subprocess.CREATE_NO_WINDOW,check=True)
        import numpy as np
        with wave.open(str(wav),'rb') as w:
            a=np.frombuffer(w.readframes(w.getnframes()),'<i2').astype('float32')
        if abs(a).max()<500 or np.std(a)<60:
            raise ValueError('参考声音过小，换一条清晰录音。')
        engine=Engine(next(iter(voices().values())),req['lang'],'adapt')
        try:
            if not engine.extract(engine.ctx,os.fsencode(wav),text.encode(),os.fsencode(tmp)):
                raise RuntimeError('提取 ICL 失败，请检查参考音频。')
        finally:
            engine.close()
        data=json.loads(tmp.read_text('utf-8-sig'))
        if not data.get('reference_token_ids') or not data.get('reference_codes',{}).get('codes') or len(data['speaker_embedding'])!=2048:
            raise ValueError('ICL 预设不完整。')
        tmp.replace(target)
        title.write_text(name,'utf8')
        return dict(voice='风格 · '+name,cached=False)
    finally:
        wav.unlink(missing_ok=True)
        tmp.unlink(missing_ok=True)

def audition(folder,req):
    line=b.spoken_text(req['text'])
    if not line:raise ValueError('这段只有符号，配音时将作为停顿。请选含文字或数字的短句试听。')
    lang=req['lang']
    if b.estimate(line,lang)>32 or len(line)>300:
        raise ValueError('请用 30 秒以内的短句试听。')
    prompt=voices()[req['voice']]
    mode=b.resolve_mode(prompt,lang,req['choice'])
    source=b.source_for(prompt,mode)
    custom=q.params(req['sampling'])
    flags=q.effects(req['effects'])
    check_device()
    e=Engine(source,lang,mode)
    records=[]
    try:
        if mode=='adapt':
            from language_ref import prepare
            prepare(e,folder,dict(lang=lang),source,lambda _:None,lambda:False)
        for label,settings in [('A',q.DEFAULT),('B',custom)]:
            if label=='B' and custom==q.DEFAULT:
                break
            e.sampling=settings
            first=[]
            t=time.perf_counter()
            data=e.render(line,b.estimate(line,lang),lambda _:first.append(time.perf_counter()-t),lambda:False)
            dt=time.perf_counter()-t
            path=folder/(label+'_原声.wav')
            b.write_pcm(path,[data],lambda:False)
            records.append(dict(sampling=settings,first=first[0],rtf=dt*48000/len(data),elapsed=dt,edges=e.last_edges))
    finally:
        e.close()
    clean=q.process(path,20,flags,records[-1]['edges'],lambda:False) if any(flags.values()) else path
    return dict(a=str(folder/'A_原声.wav'),raw=str(path),b=str(clean),records=records,mode=mode)

def main():
    folder=b.safe_dir(Path(sys.argv[1]))
    req=json.loads((folder/'request.json').read_text('utf8'))
    try:
        with (b.HOME/'engine.lock').open('a+b') as lock:
            try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            except OSError:raise RuntimeError('正在配音，请等待当前任务完成。')
            res=(style if req['action']=='style' else audition)(folder,req)
    except Exception as e:
        traceback.print_exc()
        res=dict(error=str(e))
    (folder/'result.json').write_text(json.dumps(res,ensure_ascii=False,indent=2),'utf8')

if __name__=='__main__':
    main()

