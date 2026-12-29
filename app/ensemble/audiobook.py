"""从各章最终 WAV 顺序流入 FFmpeg，写入 M4B 章节和图书信息。"""
import re,subprocess,time,uuid,wave
from pathlib import Path
import chapters as ch
from scriptbook import b,write_text_atomic
from voiceset import n

CHAPTER_GAP=15600

def pcm_blocks(path,frames,start,end,check):
    """按采样帧读取章内半开区间，M4B 和分集共用。"""
    if not 0<=start<=end<=frames:raise ValueError('章内范围无效')
    with wave.open(str(path),'rb') as src:
        if src.getparams()[:4]!=(1,2,24000,frames):raise ValueError('章节音频已变化')
        src.setpos(start)
        while start<end:
            check()
            count=min(end-start,48000)
            data=src.readframes(count)
            if len(data)!=count*2:raise ValueError('章节 WAV 不完整')
            yield data
            start+=count

def clean(s):
    return ' '.join(s.split())

def escape(s):
    return re.sub(r'([\\;#=])',r'\\\1',clean(s))

def export(folder,j,req,stop,note):
    rows=ch.catalog(folder,j)
    wanted=set(req['keys'])
    chosen=[r for r in rows if r['key'] in wanted]
    if not chosen or [r['key'] for r in chosen]!=req['keys']:
        raise ValueError('章节已变化，请重新选择')
    title=clean(req['title'])
    if not title:raise ValueError('请填写书名')
    artist=clean(req.get('artist',''))
    lines=[';FFMETADATA1','title='+escape(title),'album='+escape(title),'genre=Audiobook']
    if artist:lines.append('artist='+escape(artist))
    cursor=0
    plan=[]
    for i,c in enumerate(chosen):
        if ch.summary(c)!='完成':raise ValueError(f"第 {c['num']} 章未完成，请先分章续跑")
        rec=c['record']
        gap=CHAPTER_GAP if i+1<len(chosen) else 0
        end=cursor+rec['frames']+gap
        lines.extend(['[CHAPTER]','TIMEBASE=1/24000',f'START={cursor}',f'END={end}','title='+escape(c['title'])])
        plan.append((folder/ch.OUT/rec['dir']/'完整配音.wav',rec['frames'],gap,c['title']))
        cursor=end
    target=folder/'有声书'
    target.mkdir(exist_ok=True)
    safe=re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',title)[:55].strip(' .') or '有声书'
    stem=safe+' · '+time.strftime('%Y%m%d-%H%M%S')
    out=target/(stem+'.m4b')
    if out.exists():out=target/(stem+'-'+uuid.uuid4().hex[:5]+'.m4b')
    tmp=target/('building-'+uuid.uuid4().hex[:10]+'.m4b')
    meta=tmp.with_suffix('.ffmeta')
    exe=next((b.HOME/'runtime/ffmpeg/imageio_ffmpeg/binaries').glob('ffmpeg*.exe'))
    cmd=[str(exe),'-hide_banner','-loglevel','error','-nostdin','-f','s16le','-ar','24000','-ac','1','-i','pipe:0',
        '-f','ffmetadata','-i',str(meta),'-map','0:a:0','-map_metadata','1','-map_chapters','1',
        '-c:a','aac','-b:a','96k','-movflags','+faststart','-f','ipod',str(tmp)]
    def check():
        if stop():raise n.Stopped()
    try:
        write_text_atomic(meta,'\n'.join(lines)+'\n')
        total=0
        last=0
        with subprocess.Popen(cmd,stdin=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW) as proc:
            try:
                for idx,(path,frames,gap,label) in enumerate(plan,1):
                    check()
                    for data in pcm_blocks(path,frames,0,frames,check):
                        proc.stdin.write(data)
                        total+=len(data)//2
                        if time.monotonic()-last>.4:
                            note(f'制作 M4B · {idx}/{len(plan)}  {label[:24]}',total,cursor)
                            last=time.monotonic()
                    proc.stdin.write(bytes(2*gap))
                    total+=gap
                proc.stdin.close()
                while proc.poll() is None:
                    check()
                    time.sleep(.08)
                if proc.returncode or not tmp.stat().st_size:raise RuntimeError('FFmpeg 编码失败，请查看运行日志')
            finally:
                if proc.poll() is None:proc.terminate()
        check()
        tmp.rename(out)
        return out
    finally:
        meta.unlink(missing_ok=True)
        tmp.unlink(missing_ok=True)

