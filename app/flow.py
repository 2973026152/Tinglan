import os,uuid,shutil,copy
from pathlib import Path
import scriptbook as s,chapters as ch,quality,book as b
from voiceset import exclusive
here=Path(__file__).resolve().parent
index=b.HOME/'config/项目分类.json'
trash=b.HOME/'项目回收站45'

def library(app):
    meta=app.read(index,{})
    return dict(names=app.projects(),meta=meta,trash=[p.name for file in trash.glob('*/project.json') for p in [file.parent] if not p.is_junction() and not p.is_symlink()])
def manage(app,d):
    cmd=d['op'];name=d.get('name','')
    if cmd=='list':return library(app)
    app.check(app.job.get('state')!='busy','请等待队列结束')
    with exclusive():
        if cmd=='restore':
            app.check(name in library(app)['trash'] and trash.resolve()==trash,'回收站记录无效')
            f=trash/name
            dest=s.ROOT/name
            app.check(not dest.exists(),'已有同名项目，不能覆盖')
            f.rename(dest)
        else:
            f=app.project(name)
            app.check(f==s.ROOT/name and f.parent==s.ROOT and not f.is_junction(),'项目路径异常')
            meta=app.read(index,{})
            if cmd=='delete':
                app.check(d['confirm']==name and d['rev']==s.digest(s.load(f)),'项目名不符或版本已变')
                trash.mkdir(exist_ok=True)
                app.check(trash.resolve()==trash and not (trash/name).exists(),'回收站已有同名项目或路径无效')
                f.rename(trash/name)
            elif cmd in ('archive','group'):
                entry=meta.setdefault(name,{})
                if cmd=='archive':entry['archived']=bool(d['value'])
                else:entry['group']=d['value'].strip()[:40]
                s.write_json_atomic(index,meta)
            else:raise ValueError('未知操作')
    return library(app)

def pending(j,rows):
    return [[c['num'],u['id']] for c in rows for u in c['units'] if not u['skip'] and u['kind']!='break' and (u['review'] or u['role']=='unknown')]

def quickcopy(app,folder,d):
    with exclusive():
        j=s.load(folder)
        app.check(s.digest(j)==d['rev'],'请刷新项目')
        voice=d['voice'];app.check(voice in app.bank,'请选择兜底音色')
        changed=[]
        for u in j['units']:
            if u['skip'] or u['kind']=='break':continue
            r=j['cast'].get(u['role'],{})
            missing=u['role']=='unknown' or (r.get('styles',{}).get(u['emotion']) or r.get('voice')) not in app.bank
            if missing or u['review']:
                changed.append([u['id'],u['role'],u['review'],missing])
                if missing:
                    k='FAST45'
                    while k in j['cast'] and j['cast'][k]['voice']!=voice:k+='x'
                    if k not in j['cast']:
                        j['cast'][k]=s.role('快速制作兜底',voice)
                        j['cast'][k]['mode']='直接 ICL' if app.bank[voice]['lang']=='中文' else '目标语适配'
                    u['role']=k
                u['review']=False
        if not changed:return folder.name
        dest=b.named_folder(s.ROOT,folder.name[:45]+' · 快速制作')
        j['revision']+=1
        s.create(dest,j)
        if (folder/ch.MAP).is_file():shutil.copyfile(folder/ch.MAP,dest/ch.MAP)
        s.write_json_atomic(dest/'快速制作记录.json',dict(source=folder.name,rev=d['rev'],items=changed))
        return dest.name

