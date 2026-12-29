"""仅在分章制作时对已有检测提示做小范围修正，不覆盖原始缓存。"""
import json,re,wave,traceback
from scriptbook import b,digest,write_json_atomic,write_text_atomic
import checks,native as n

VERSION='chapter_qc_3'
R=n.RATE
EDGE={'开头过长','尾部过长'}

def exclamation(text):
    # 只缩短纯感叹声的重复元音，任何实词、数字或混合对白都交给人工。
    match=re.fullmatch(r'([\s「『“"（(]*[呀哇唔哦呜咦欸噫]?)([啊呀哇呜哦唔])\2{5,}([—？！!?…。」』”"）)\s]*)',text)
    if match:
        prefix,vowel,end=match.groups()
        # 保留开口音，交给延长号表达持续发声，避免把每个「啊」分开读。
        if prefix.endswith(vowel):prefix=prefix[:-1]
        if not end.startswith(('—','…')):end='——'+end
        return prefix+vowel+end

def trim(pcm,labels):
    import numpy as np
    samples=np.frombuffer(pcm,'<i2')
    # 单点超过约 -60 dBFS 就停止裁切，避免剪去低声开口与气声。
    audible=np.flatnonzero((samples>32)|(samples< -32))
    if not audible.size:return 0,0
    head=int(audible[0]);tail=len(samples)-int(audible[-1])-1
    left=head-round(.22*R) if '开头过长' in labels and head>=1.6*R else 0
    right=tail-round(.25*R) if '尾部过长' in labels and tail>=1.8*R else 0
    return left,right

def auto(path,meta,text,lang,render,stop):
    labels={row[0] for row in meta['issues']}
    # 通用时长估算会把每个重复元音算作一个字，可能漏掉逐字卡顿。
    prompt=exclamation(text) if meta['frames']>=R*5 else None
    if prompt and '时长异常' not in labels:
        meta=dict(meta,issues=[*meta['issues'],['感叹声异常拖长',0,False]])
    if not prompt and not labels.intersection(EDGE):return path,meta,None
    dest=path.with_name(digest([VERSION,path.stem,meta['hash'],lang])+'.wav')
    info=dest.with_suffix('.json')
    try:
        result=json.loads(info.read_text('utf8'))
        if result['accepted']:
            if b.frames(dest)==result['frames'] and b.fingerprint(dest)==result['hash']:
                return dest,result,result['action']
        else:return path,meta,result['action']
    except (OSError,ValueError,KeyError,TypeError):pass
    if stop():raise n.Stopped()
    def keep(reason,remember=True):
        if remember:write_json_atomic(info,dict(accepted=False,action=reason))
        return path,meta,reason
    if prompt:
        try:
            pcm,new=render(prompt)
        except n.Stopped:raise
        except n.Suspect:
            return keep('重读未通过，保留原声')
        except RuntimeError:
            traceback.print_exc()
            return keep('重读不可用，保留原声',False)
        seconds=len(pcm)/(2*R)
        if not .7<=seconds<=min(4,meta['frames']/R*.75):
            return keep('重读时长不合适，保留原声')
        action=f"感叹声重读 {meta['frames']/R:.2f} → {seconds:.2f} 秒"
        new['prompt']=prompt
    else:
        with wave.open(str(path),'rb') as w:original=w.readframes(w.getnframes())
        left,right=trim(original,labels)
        if not (left or right):return keep('有微弱声音，保留原声')
        pcm=original[left*2:len(original)-right*2]
        if len(pcm)<R:return keep('有效片段太短，保留原声')
        new=dict(edges=[e-left for e in meta['edges'] if left<e<len(pcm)//2+left],
                 removed=[left,right])
        action=f'裁静音 头 {left/R:.2f} / 尾 {right/R:.2f} 秒'
    if stop():raise n.Stopped()
    issues=checks.inspect_pcm(pcm,b.estimate(prompt or text,lang))
    if (prompt and issues) or any(hard or label=='几乎无声' for label,_,hard in issues):
        return keep('复检未通过，保留原声')
    b.write_pcm(dest,[pcm],stop)
    new.update(action=action,accepted=True,issues=issues,hash=b.fingerprint(dest),frames=len(pcm)//2,
               source=meta['source'],original=path.name)
    write_json_atomic(info,new)
    return dest,new,action

def review(folder,j,chapters):
    import chapters as ch
    entries=[]
    done=0
    for c in chapters:
        if ch.summary(c)!='完成':continue
        done+=1
        groups=ch.read(folder/ch.OUT/c['record']['dir']/'timeline.json')['groups']
        for index,g in enumerate(groups):
            action=g.get('qc','')
            issues='、'.join(dict.fromkeys(issue[0] for issue in g['issues']))
            if not action and not issues:continue
            t=checks.stamp(g['start']/R)
            text=' '.join(j['text'][g['a']:g['z']].split())
            label=' · '.join(x for x in (issues,action) if x)
            values=(c['num'],index+1,t,j['cast'][g['role']]['name'],label,text)
            entries.append((c,index,g,values))
    entries.sort(key=lambda row:not row[2]['issues'])
    pending=sum(bool(g['issues']) for _,_,g,_ in entries)
    title=f'完成章 {done}/{len(chapters)}    待复听 {pending} 组    已自动处理且复检通过 {len(entries)-pending} 组'
    return title,entries

def report(folder,j,chapters):
    import chapters as ch
    title,entries=review(folder,j,chapters)
    lines=[title,'章节\t声音组\t章内起点\t角色\t提示或处理\t原文']
    lines.extend('\t'.join(map(str,values)) for _,_,_,values in entries)
    write_text_atomic(folder/ch.OUT/'分章复听清单.txt','\n'.join(lines))
    return title,entries

