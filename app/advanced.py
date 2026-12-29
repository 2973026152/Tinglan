"""沿用 3.3 的追加快照、标签校验和独占式 CPU 对齐。"""
from pathlib import Path
import sys,json,uuid,subprocess,os,re
import scriptbook as s,append_book,book,chapters
from voiceset import exclusive

def handle(folder,d):
    j=s.load(folder)
    if s.digest(j)!=d['rev']:raise ValueError('项目已改变，请先刷新')
    action=d['action']
    if action=='template':
        export=folder/'通用标注'/uuid.uuid4().hex[:8]
        export.mkdir(parents=True)
        s.export_labels(export,j)
        if '--check' not in sys.argv:os.startfile(str(export))
        return str(export)
    if action=='restore':
        append_book.restore(folder,j)
        return '已恢复追加前的工程和索引'
    path=Path(d['path'])
    if not path.is_file() or not path.is_absolute():raise ValueError('请选择本机文件')
    digest=book.fingerprint(path)
    if d.get('apply') and digest!=d.get('digest'):raise ValueError('文件已更改，请重新预览')
    if action=='append' and path.suffix.lower()=='.txt':
        text=book.read_txt(path)
        if not text.strip():raise ValueError('追加内容为空')
        if not d.get('apply'):return dict(digest=digest,summary=f'追加 {len(text):,} 字。正文开头　{text.strip()[:90]}')
        out=append_book.append(folder,j,text,path.stem)
        return f'已追加，现有 {len(chapters.catalog(folder,out))} 章。请检查新章角色。'
    if action=='tags' and path.suffix.lower()=='.json':
        rows=json.loads(path.read_text('utf-8-sig'))
        locked={u['id'] for u in j['units'] if u['lock']}
        changed,missing=s.apply_tags(j,rows)
        if not d.get('apply'):
            skip=sum(r['unit_id'] in locked for r in rows)
            return dict(digest=digest,summary=f'共 {len(rows)} 条，更新 {changed} 条，跳过锁定 {skip} 条。未覆盖的 {missing} 条保持原样。')
        if changed:
            with exclusive():
                if s.digest(s.load(folder))!=d['rev']:raise ValueError('项目已变化')
                backup=folder/'4.0编辑历史';backup.mkdir(exist_ok=True)
                s.write_json_atomic(backup/(uuid.uuid4().hex+'.json'),s.load(folder))
                j['revision']+=1;s.save(folder,j)
        return f'已更新 {changed} 个单元'
    raise ValueError('请选择对应格式的文件')

def align(folder,d,job):
    # 对齐脚本自行取得 engine.lock，父进程不能重复加锁。
    src=Path(d['path']).resolve()
    if not src.is_relative_to(folder.resolve()) or src.suffix.lower() not in ('.wav','.mp3') or not src.is_file():
        raise ValueError('请选择当前项目目录中的 WAV 或 MP3')
    if not src.with_suffix('.srt').is_file():raise ValueError('缺少同名 SRT 字幕')
    def candidates():return {p for p in src.parent.glob('*.srt') if p.stem.startswith(src.stem+'·对齐候选-')}
    before=candidates()
    tool=book.HOME/'app/align.py'
    if not (book.HOME/'runtime/align/crispasr.exe').exists() or not (book.HOME/'models/align/qwen3-forced-aligner-0.6b-q8_0.gguf').exists():raise ValueError('请先安装 04 可选离线对齐包')
    job.update(msg='正在离线对齐，保留原字幕')
    with subprocess.Popen([sys.executable,'-B','-X','utf8',str(tool),str(src)],creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf8',errors='replace') as proc:
        last=''
        for line in proc.stdout:
            if line.strip():last=line.strip()
            if re.fullmatch(r'\d+ \d+',last):
                i,total=map(int,last.split())
                job.update(msg=f'正在对齐 {i} / {total} 条',i=i,total=max(1,total))
        if proc.wait():raise ValueError('对齐失败，'+last[-180:])
    new=candidates()-before
    if not new:raise ValueError('本次没有通过校验的候选。'+last)
    job.update(state='ok',msg=last,path=str(next(iter(new))),i=1,total=1,outcome='align')

