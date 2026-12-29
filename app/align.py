"""仅手动运行。严格保留原字幕文本，只调整可靠的起止时间。"""
import os,sys,subprocess,re,tempfile,wave,time
from pathlib import Path
here=Path(__file__).resolve().parent
root=here.parent
sys.path[:0]=[str(here),str(here/'ensemble')]
os.environ.update(TMP=str(root/'cache/temp'),TEMP=str(root/'cache/temp'),OPENBLAS_NUM_THREADS='4')
from voiceset import exclusive
from produce import fmt
def parse(s):
    rows=[]
    for block in re.split(r'\n\s*\n',s.strip()):
        parts=block.strip().splitlines()
        if not parts:continue
        values=list(map(int,re.findall(r'\d+',parts[1])))
        if len(values)!=8:raise ValueError('需要标准 SRT')
        def ms(h,m,s,w):return ((h*60+m)*60+s)*1000+w
        rows.append((ms(*values[:4]),ms(*values[4:]),'\n'.join(parts[2:])))
    return rows
def format_rows(rows):
    return '\n'.join(f'{i}\n{fmt(a*24,1000)} --> {fmt(z*24,1000)}\n{s}\n' for i,(a,z,s) in enumerate(rows,1))
def align(src,audio):
    rows=parse(src.with_suffix('.srt').read_text('utf-8-sig'))
    out=[];failed=[];start=time.monotonic()
    with exclusive(),tempfile.TemporaryDirectory(dir=root/"cache/temp") as tmp,wave.open(str(audio),'rb') as w:
        if w.getparams()[:3]!=(1,2,24000):raise ValueError('需要听澜 24 kHz 单声道 WAV')
        t=Path(tmp)
        def one(i,k):
            a=rows[i][0];z=rows[k-1][1]
            if z<=a or a<0 or z*24>w.getnframes()+24:raise ValueError('字幕超出录音范围')
            w.setpos(a*24)
            with wave.open(str(t/'in.wav'),'wb') as q:
                q.setparams((1,2,24000,0,'NONE',''));q.writeframes(w.readframes((z-a)*24))
            (t/'in.srt').write_text(format_rows([(x-a,y-a,s) for x,y,s in rows[i:k]]),'utf8')
            dest=t/'out.srt';dest.unlink(missing_ok=True)
            cmd=[str(root/'runtime/align/crispasr.exe'),'--align-only','-ng','-t','6','-am',str(root/'models/align/qwen3-forced-aligner-0.6b-q8_0.gguf'),'-f','in.wav','--text-file','in.srt','--align-granularity','segment','--align-format','srt','--align-output','out.srt']
            r=subprocess.run(cmd,cwd=t,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                aligned=parse(dest.read_text('utf-8-sig')) if r.returncode==0 and dest.exists() else []
                assert len(aligned)==k-i
                fresh=[]
                for (l,h,s),(old,end,text) in zip(aligned,rows[i:k]):
                    l+=a;h+=a
                    if not (old-120<=l<h<=end+120 and h-l>=100 and h-l>=.45*(end-old)):raise ValueError()
                    if fresh and fresh[-1][1]>l:raise ValueError()
                    fresh.append((max(old,l),min(end,h),text))
                out.extend(fresh)
            except (AssertionError,IndexError,ValueError):
                if k-i>1:
                    m=(i+k)//2;one(i,m);one(m,k)
                else:failed.append(i+1);out.append(rows[i])
        i=0
        while i<len(rows):
            k=i+1
            while k<len(rows) and rows[k][1]-rows[i][0]<=21000:k+=1
            one(i,k);i=k
            print(i,len(rows),flush=True)
    report=f'共 {len(rows)} 条，模型通过 {len(rows)-len(failed)} 条，保留原时间 {failed}，用时 {time.monotonic()-start:.1f} 秒'
    print(report)
    name=src.stem+'·对齐候选-'+time.strftime('%Y%m%d-%H%M%S')
    (src.parent/(name+'.txt')).write_text(report,'utf8')
    if len(failed)<len(rows):(src.parent/(name+'.srt')).write_text(format_rows(out),'utf8')
if __name__=='__main__':
    src=Path(sys.argv[1]).resolve()
    if src.suffix.lower()=='.mp3':
        with tempfile.TemporaryDirectory(dir=root/"cache/temp") as t:
            decoded=Path(t)/'decoded.wav'
            exe=next((root/'runtime/ffmpeg/imageio_ffmpeg/binaries').glob('ffmpeg*.exe'))
            subprocess.run([str(exe),'-v','error','-nostdin','-i',str(src),'-ar','24000','-ac','1',str(decoded)],check=True,creationflags=subprocess.CREATE_NO_WINDOW)
            align(src,decoded)
    else:align(src,src)

