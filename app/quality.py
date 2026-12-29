"""声音微调参数与离线 CPU 处理。原声 WAV 永不就地覆盖。"""
import subprocess,wave
from pathlib import Path
from native import RATE,Stopped
HOME=Path(__file__).resolve().parents[1]
DEFAULT=dict(temperature=.90,top_p=1.,top_k=50,penalty=1.05)
FOCUSED=dict(DEFAULT,temperature=.85,top_p=.95)
FIELDS=[('temperature','Temperature',.65,1.05,.01),('top_p','Top-P',.7,1.,.01),
        ('top_k','Top-K',10,100,1),('penalty','重复惩罚',1.,1.2,.01)]
FX={'seams':'接缝修复','deess':'轻去齿音','soft':'高频柔化'}

def params(values=None):
    out=DEFAULT.copy()
    for k,label,lo,hi,_ in FIELDS:
        try:x=float((values or {}).get(k,out[k]))
        except (ValueError,TypeError):raise ValueError(f'{label} 请填写数字') from None
        if not lo<=x<=hi or (k=='top_k' and not x.is_integer()):
            raise ValueError(f'{label} 需在 {lo} 至 {hi} 之间')
        out[k]=int(x) if k=='top_k' else round(x,3)
    return out

def effects(flags=None):
    return {k:bool((flags or {}).get(k,False)) for k in FX}

def filters(flags):
    chain=[]
    if flags.get('deess'):
        chain.append('adynamicequalizer=mode=cutabove:dfrequency=7000:dqfactor=1.7:threshold=0.026:tfrequency=7000:tqfactor=1.45:attack=2:release=48:ratio=4:range=2.5')
    if flags.get('soft'):
        chain.append('highshelf=f=8200:t=q:w=0.7:g=-1.1')
    return chain

def repair(path,positions,stop):
    # 仅在明确的流式块边缘检测差分离群点。在跳变两侧各 1 ms 内平滑，样本数不变。
    import numpy as np
    count=0
    with path.open('r+b') as f:
        with wave.open(f,'rb') as w:
            frames=w.getnframes()
            w.readframes(1)
            start=f.tell()-2
        weight=.5-.5*np.cos(np.linspace(0,np.pi,24))
        for pos in positions:
            if stop():raise Stopped()
            if pos<240 or pos+240>frames:continue
            f.seek(start+2*(pos-240))
            x=np.frombuffer(f.read(960),'<i2').astype(float)
            d=np.diff(x)
            step=d[239]
            typical=np.percentile(np.abs(np.r_[d[:239],d[240:]]),99)
            if abs(step)<max(1400,6*typical):continue
            delta=step-.5*(d[238]+d[240])
            y=x[216:264]+.5*delta*np.r_[weight,-weight[::-1]]
            if abs(y).max()>32766:continue
            f.seek(start+2*(pos-24))
            f.write(np.rint(y).astype('<i2').tobytes())
            count+=1
    return count

def edges(job,gap):
    at=0
    for p in job['parts']:
        if at:at+=round(gap(job['text'],p['a'])*RATE)
        if 'edges' in p:
            for off in p['edges']: yield at+off
        else:
            # 旧版只有片段长度。此机 1.5 秒块实际 19 帧，每帧 1920 个样本。
            # 只在推算位置搜索，仍要求跳变超过局部差分 99 分位的六倍。
            cur=at
            for i,(a,z,n) in enumerate(p.get('clips',[])):
                if i:cur+=round(gap(job['text'],a)*RATE)
                yield from range(cur+36480,cur+n,36480)
                cur+=n
        at+=p['frames']

def process(src,step,flags,positions,stop,compact_job=None):
    import shutil
    flags=effects(flags)
    suffix='_'.join(v for k,v in FX.items() if flags[k])
    if compact_job:suffix=(suffix+'_' if suffix else '')+'自适应停顿'
    dest=src.with_name(src.stem.replace('_原速','')+'_'+suffix+f'_{step/20:.2f}倍.wav')
    tmp=dest.with_suffix('.partial.wav')
    clean=dest.with_suffix('.seams.wav')
    shorter=dest.with_suffix('.gap.wav')
    removed=0
    try:
        source=src
        if flags['seams']:
            shutil.copyfile(src,clean)
            count=repair(clean,positions,stop)
            print('Seam corrections:',count,flush=True)
            source=clean
        if compact_job:
            import checks
            removed=checks.compact(source,shorter,compact_job,stop)
            print('Pause reduction seconds',removed/RATE,flush=True)
            source=shorter
        chain=filters(flags)
        if step!=20:
            from book import tempo_chain
            chain.append(tempo_chain(step/20))
        if chain:
            exe=next((HOME/'runtime/ffmpeg/imageio_ffmpeg/binaries').glob('ffmpeg*.exe'))
            cmd=[str(exe),'-nostdin','-v','error','-y','-i',str(source),'-af',','.join(chain),
                 '-ar',str(RATE),'-ac','1','-c:a','pcm_s16le',str(tmp)]
            with subprocess.Popen(cmd,creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.DEVNULL) as p:
                while p.poll() is None:
                    if stop():
                        p.terminate()
                        raise Stopped()
                    try:p.wait(.1)
                    except subprocess.TimeoutExpired:pass
                if p.returncode:raise RuntimeError('FFmpeg 处理失败，原速文件已保留。')
        else:
            source.replace(tmp)
        with wave.open(str(src),'rb') as a,wave.open(str(tmp),'rb') as b:
            n,m=a.getnframes()-removed,b.getnframes()
            if b.getparams()[:3]!=(1,2,RATE) or not m or abs(m*step/20-n)>(0 if step==20 else max(RATE,.025*n)):
                raise RuntimeError('处理后音频长度异常，原速文件已保留。')
        if stop():raise Stopped()
        tmp.replace(dest)
        return dest
    finally:
        tmp.unlink(missing_ok=True)
        clean.unlink(missing_ok=True)
        shorter.unlink(missing_ok=True)

