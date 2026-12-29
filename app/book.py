"""分段、任务存档及 WAV 后期。文本始终用原文的半开区间定位。"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import uuid
import wave
from native import RATE, ROOT, Stopped, resolve_mode, source_for

HOME = Path(__file__).resolve().parents[1]
DEFAULT = HOME/'作品'
ORIGINAL = '完整配音_原速.wav'
LEX = re.compile(r"[a-zA-ZÀ-žА-я]+(?:['’-][a-zA-ZÀ-žА-я]+)*|\d|[^\s]")
ENDS = re.compile(r'''(?:[。！？!?…]+|(?<!\d)\.(?!\d)|[；;])["'”’」』）》】)\]]*[^\S\n]*|\n+''')
SOFT = re.compile(r'[,，、:：—\s]+')
PUNCT = '“”‘’«»「」『』【】（）()《》〈〉[]"\''

# 只清理送给模型的副本。原文和所有断点、标记仍按原字符位置计算。
PAUSE_SECONDS = .16
_BORDER = re.compile(r'[$＄#＃*＊=＝_＿~～@＠^＾|｜※☆★◆◇●○■□✦✧•─━═▓▒░]{2,}|[-－—]{3,}')
_INVISIBLE = str.maketrans('', '', '\ufeff\u200b\u2060\u00ad')

def spoken_text(text):
    lines=[]
    for raw in text.split('\n'):
        line=raw.translate(_INVISIBLE).strip()
        # 纯标点、货币符号、装饰线和表情行都只停顿。保留各语种文字和数字。
        if not any(ch.isalnum() for ch in line):
            lines.append('')
            continue
        # 从两端匹配，避免删除正文内部的金额、算式、引号和语气标点。
        for _ in range(2):
            while match := _BORDER.match(line):
                line=line[match.end():].lstrip()
            line=line[::-1]
        lines.append(line)
    return '\n'.join(lines).strip()

def estimate(text, lang):
    text=spoken_text(text)
    if not text:
        return PAUSE_SECONDS
    seconds = 0.
    for t in LEX.findall(text):
        if t in PUNCT:
            continue
        if t in '。！？…!?；;.':
            seconds += .32
        elif t in '，、:：,—':
            seconds += .17
        elif re.match('[a-zA-ZÀ-žА-я]',t):
            seconds += .18 + .046*len(t)
        elif lang == '日语':
            seconds += .15 if '\u3040' <= t <= '\u30ff' else .29
        else:
            seconds += .22
    return max(.1,seconds) + .26*len(re.findall(r'\n+',text.strip()))

def boundary(s, lang, target, low, high):
    # 优先完整句，并在接近目标时偏好换行。
    candidates = []
    for pattern in (ENDS,SOFT):
        prev = 0
        elapsed = 0
        for match in pattern.finditer(s):
            k = match.end()
            elapsed += estimate(s[prev:k],lang)
            prev = k
            if elapsed > high:
                break
            if elapsed >= low and s[k:].strip() and s[:k].strip():
                candidates.append((abs(elapsed-target) - (min(8,target*.08) if '\n' in match[0] else 0),k))
        if candidates:
            return min(candidates)[1]
    # 无标点长句按字符安全分开，不截去余文。
    left,right = 1,len(s)-1
    while left < right:
        mid = (left+right)//2
        if estimate(s[:mid],lang) < target:
            left = mid+1
        else:
            right = mid
    return left

def segment(a,b):
    return dict(a=a,b=b,id=uuid.uuid4().hex[:10])

def plan(text,lang):
    if not text.strip() or '\0' in text:
        raise ValueError('请输入有效正文，或重新选择 TXT 编码。')
    pos, parts = 0,[]
    while pos < len(text):
        sample = text[pos:pos+5500]
        if not sample.strip():
            sample = text[pos:pos+len(text[pos:])-len(text[pos:].lstrip())+5500]
        length = estimate(sample,lang)
        if length <= 224 and pos+len(sample)==len(text):
            end = len(text)
        else:
            target = length/2 if length < 360 or 420 < length <= 448 else 195
            end = pos+boundary(sample,lang,target,min(176,target*.85),min(224 if target>210 else 210,target+22))
            if not text[pos:end].strip():
                end = pos+len(sample)-len(sample.lstrip())+1
            if end>=len(text) or not text[end:].strip():
                end = len(text)
        parts.append(segment(pos,end))
        pos = end
    return parts

def phrases(text,a,b,lang):
    # 每次推理到一个自然段末或约 40 秒处，保留连续叙述的上下文。
    pos = a
    for m in re.finditer(r'[^\n]+(?:\n+|$)',text[a:b]):
        end = a+m.end()
        if not text[pos:end].strip():
            continue
        while estimate(text[pos:end],lang)>48:
            trimmed = pos+len(text[pos:end])-len(text[pos:end].lstrip())
            k = trimmed+boundary(text[trimmed:end].rstrip(),lang,37,22,46)
            yield pos,k
            pos = k
        yield pos,end
        pos = end

def read_txt(path):
    data = path.read_bytes()
    for enc in (('utf-16',) if data.startswith((b'\xff\xfe',b'\xfe\xff')) else ('utf-8-sig','gb18030')):
        try:
            text = data.decode(enc)
            if '\0' not in text:
                return text.replace('\r\n','\n').replace('\r','\n')
        except UnicodeDecodeError:
            pass
    raise ValueError('请将文本另存为 UTF-8 编码。')

def fingerprint(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def safe_dir(path):
    path = path.resolve()
    if not path.is_relative_to(HOME) or any(path.is_relative_to(HOME/k) for k in ['app','runtime','models','voices','config','cache']):
        raise ValueError('请选择听澜目录内的作品文件夹')
    return path

def named_folder(base,name):
    name=name.strip()
    if not name or name.endswith('.') or any(c in '<>:"/\\|?*' or ord(c)<32 for c in name):
        raise ValueError('请填写有效任务名，避免斜杠、冒号、问号、星号和末尾句点。')
    if os.path.isreserved(name) or len(name)>80:
        raise ValueError('请避开 Windows 保留名称，任务名不超过 80 个字符。')
    parent=safe_dir(base)
    folder=parent/name
    i=1
    while os.path.lexists(folder):
        i+=1
        folder=parent/f'{name}（{i}）'
    if len(str(folder))>192:
        raise ValueError('文件夹路径过长，请缩短名称或输出目录。')
    return folder

def create(folder,text,lang,voice,prompt,parts,choice='auto',sampling=None,fx=None):
    import quality
    tuning=quality.params(sampling)
    mode = resolve_mode(prompt,lang,choice)
    src = source_for(prompt,mode)
    digest = fingerprint(src)
    safe_dir(folder).mkdir(parents=True,exist_ok=False)
    (folder/'片段').mkdir()
    (folder/'原文.txt').write_bytes(text.encode())
    job = dict(version=5,sampling=tuning,effects=quality.effects(fx),name=folder.name,lang=lang,voice=voice,prompt=prompt.name,mode=mode,choice=choice,
               source_hash=digest,
               text=text, parts=parts, splits={},revision=0,merged=-1)
    save(folder,job)
    return job

def save(folder,job):
    tmp = folder/'task.tmp'
    tmp.write_text(json.dumps(job,ensure_ascii=False,indent=2),encoding='utf8')
    tmp.replace(folder/'task.json')

def read(folder):
    job = json.loads((safe_dir(folder)/'task.json').read_text('utf8'))
    pos = 0
    for p in job['parts']:
        if (('retry' in p and not re.fullmatch('[a-f0-9]{10}',p['retry'])) or p['a']!=pos or p['b']<=pos or not re.fullmatch('[a-f0-9]{10}',p['id']) or
            ('file' in p and not re.fullmatch(r'分段_\d+_[a-f0-9]{10}\.wav',p['file']))):
            raise ValueError('任务分段记录损坏')
        pos = p['b']
    if pos != len(job['text']):
        raise ValueError('任务正文长度不符')
    return job

def frames(path):
    try:
        with wave.open(str(path),'rb') as w:
            n = w.getnframes()
            if w.getparams()[:3] != (1,2,RATE) or n<1:
                return 0
            w.setpos(n-1)
            return n if len(w.readframes(1))==2 else 0
    except (OSError,EOFError,wave.Error,ValueError):
        return 0

def ready(folder,p):
    return bool(folder and p.get('file') and frames(folder/p['file'])==p.get('frames'))

def gap(text,i):
    left = text[:i].rstrip(' \t　')
    if left.endswith('\n') or text[i:i+1]=='\n':
        return .56
    if left.rstrip('”’」』）"')[-1:] in '。！？…!?；;.':
        return .25
    return .10

def write_pcm(path,blocks,stop):
    tmp = path.with_suffix('.partial')
    try:
        with wave.open(str(tmp),'wb') as w:
            w.setparams((1,2,RATE,0,'NONE','not compressed'))
            for block in blocks:
                if stop():
                    raise Stopped()
                w.writeframesraw(block)
        if not frames(tmp):
            raise ValueError('空音频')
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)

def join(path,items,text,stop):
    def blocks():
        for idx,(a,src) in enumerate(items):
            if idx:
                yield bytes(2*round(gap(text,a)*RATE))
            with wave.open(str(src),'rb') as r:
                while data:=r.readframes(65536):
                    yield data
    if sum(src.stat().st_size+28000 for _,src in items) >= 4294967295:
        raise ValueError('完整音频超过标准 WAV 的 4 GB 容量，请按章节导出。')
    write_pcm(path,blocks(),stop)

def tempo_chain(rate):
    # 各级不超过两倍，避免 FFmpeg 丢采样。
    factors=[]
    while rate>2:factors.append(2);rate/=2
    while rate<.5:factors.append(.5);rate*=2
    return ','.join(f'atempo={v:.10g}' for v in factors+[rate])

def adjusted(src,step,stop):
    if step==20:
        return src
    exe = next((HOME/'runtime/ffmpeg'/'imageio_ffmpeg'/'binaries').glob('ffmpeg*.exe'),None)
    if not exe:
        raise FileNotFoundError('未找到保音高变速组件 FFmpeg')
    speed = step/20
    dest = src.with_name(src.stem.replace('_原速','')+f'_{speed:.2f}倍.wav')
    tmp = dest.with_suffix('.partial.wav')
    try:
        with subprocess.Popen([str(exe),'-nostdin','-loglevel','error','-y','-i',str(src),
                               '-filter:a',tempo_chain(speed),'-ar','24000','-ac','1',
                               '-c:a','pcm_s16le',str(tmp)],creationflags=subprocess.CREATE_NO_WINDOW,
                               stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) as ff:
            while ff.poll() is None:
                if stop():
                    ff.terminate()
                    raise Stopped()
                try:
                    ff.wait(.15)
                except subprocess.TimeoutExpired:
                    pass
        if ff.returncode or abs(frames(tmp)*speed-frames(src))>max(RATE,frames(src)*.025) or not frames(tmp):
            raise RuntimeError('变速导出失败，请检查空间或文件是否被占用。')
        tmp.replace(dest)
        return dest
    finally:
        tmp.unlink(missing_ok=True)

