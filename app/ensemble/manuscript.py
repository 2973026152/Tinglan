"""本地逐行预览。只保存朗读略过标记和项目读音表。"""
import re
from bisect import bisect_right
from collections import Counter
from functools import lru_cache
import book as b

NUM=r'[零〇一二三四五六七八九十百千万两壹贰叁肆伍陆柒捌玖拾\d]+'
HEADING=re.compile(rf'^(?:第{NUM}[章节回部话幕篇卷集]|(?:chapter|part|book|volume)\s+[\dIVXLCDM]+|序章|序言|序幕|前言|楔子|终章|尾声|后记|番外(?:篇)?(?:{NUM})?|间章|幕间|Prologue|Epilogue)(?:[\s·：:、.．\-—「『【《].*)?$',re.I)
VOL=re.compile(rf'^第{NUM}卷(?:\s|$)')
WRAP=re.compile(r'^第\d+章\s+(.+)$')
TYPES=('重复标题','装饰分隔线','网站提示','独立网址','制作信息','疑似目录')
DEFAULT=frozenset(TYPES[:3])
def key(s):return re.sub(r'\s+','',s)

def scan(t):
    rows=[(m.start(),m[0].strip()) for m in re.finditer(r'[^\n]+',t) if m[0].strip()]
    headers=Counter(rows[i+1][1] for i,(_,s) in enumerate(rows[:-2]) if WRAP.match(s) and key(WRAP.match(s)[1])==key(rows[i+2][1]))
    marks={};sections=[];extra={}
    for i,(a,s) in enumerate(rows):
        if a in marks or a in extra:continue
        if len(s)>160:continue
        if re.fullmatch(r'[=＝_＿━─\-－—#＃$＄＊*◇◆☆★※~～·\s]{4,}',s):
            marks[a]=TYPES[1];continue
        if re.fullmatch(r'欢迎使用【[^】]+】轻小说下载[：:]?|(?:本书|本小说)(?:由|来自).{1,32}(?:整理提供|整理发布|提供下载)',s):
            marks[a]=TYPES[2];continue
        if re.fullmatch(r'(?:https?://|www\.)[a-zA-Z0-9./%?&=_+#:~-]+',s,re.I):
            marks[a]=TYPES[2] if i and marks.get(rows[i-1][0])==TYPES[2] and rows[i-1][1].startswith('欢迎使用') else TYPES[3];continue
        if re.match(r'^(?:(?:图源|扫图|录入|修图|校对|润色|翻译|汉化|嵌字|发布者|转载)[：:]|(?:台版|日版)\s+转自)',s):
            marks[a]=TYPES[4];continue
        if re.fullmatch(r'(?:目\s*录|目录页|Contents)|.{1,60}[.·…]{3,}\s*\d+',s,re.I):
            marks[a]=TYPES[5];continue
        if len(s)>88 or not (HEADING.fullmatch(s) or (re.match(rf'^第{NUM}[章回话卷幕]',s) and len(s)<=44 and not re.search(r'[。；，]',s))):continue
        wrap=WRAP.fullmatch(s)
        title=s
        nxt=i+1
        if nxt+1<len(rows) and (VOL.match(rows[nxt][1]) or (wrap and headers[rows[nxt][1]]>=2 and len(rows[nxt][1])<=85)) and not VOL.match(s):
            # 仅在站点编号、重复卷头、原书标题三者相互印证时合并。
            if key(rows[nxt+1][1])==key(wrap[1] if wrap else s):
                marks[rows[nxt][0]]=TYPES[0]
                nxt+=1
        if nxt<len(rows):
            na,ns=rows[nxt]
            if wrap and key(wrap[1])==key(ns):
                marks[a]=TYPES[0];extra[na]=ns;title=ns
            elif key(s)==key(ns):
                marks[na]=TYPES[0]
        sections.append((a,title))
    if not sections or sections[0][0]>0:sections.insert(0,(0,'卷首' if sections else '正文'))
    return rows,marks,sections

def apply(j,marks,sections,enabled,exceptions):
    starts={a:title for a,title in sections}
    titles={}
    text=j['text']
    found=set()
    for u in j['units']:
        a=u['a'];z=u['b']
        left=text.rfind('\n',0,a)+1
        if a==0:
            m=re.search(r'\S',text[:z])
            if m:left=text.rfind('\n',0,m.start())+1
        if left in starts and left not in found:
            found.add(left)
            titles[str(a)]=starts[left][:60]
        reason=marks.get(left)
        if reason and ((reason in enabled) != (left in exceptions)):
            u['skip']='净化 · '+reason
    if not any(not u['skip'] and u['kind']!='break' for u in j['units']):
        raise ValueError('选择范围内没有可朗读的内容，请调整范围或取消部分净化。')
    # 前置装饰和仅含卷名的区域并入下一章，避免生成只有分隔线的空章。
    titles.setdefault('0','卷首')
    points=sorted(map(int,titles))
    counts={a:0 for a in points}
    for u in j['units']:
        if not u['skip'] and u['kind']!='break':
            counts[points[bisect_right(points,u['a'])-1]]+=1
    merged={}
    carry=None
    for idx,a in enumerate(points):
        if not counts[a] or (counts[a]==1 and VOL.match(titles[str(a)]) and idx<len(points)-1):
            if carry is None:carry=a
            continue
        merged[str(a if carry is None else carry)]=titles[str(a)]
        carry=None
    j['reader_headings']=merged or {'0':'正文'}

def parse_rules(raw):
    result={}
    for line,s in enumerate(raw.splitlines(),1):
        if not s.strip():continue
        if s.count('=')!=1:raise ValueError(f'第 {line} 行请使用 原词=读法')
        word,value=(p.strip() for p in s.split('='))
        if not word or not b.spoken_text(value) or len(word)>60 or len(value)>100 or word==value:
            raise ValueError(f'第 {line} 行需填写不同的原词和有效读法，原词最长 60 字，读法最长 100 字。')
        if word in result:raise ValueError(f'重复的原词：{word}')
        result[word]=value
    return result

@lru_cache(maxsize=8)
def pattern(words):
    return re.compile('|'.join(map(re.escape,sorted(words,key=len,reverse=True))))

def pronounce(text,rules):
    if not rules:return text
    return pattern(tuple(rules)).sub(lambda m:rules[m[0]],text)

def chapter_rules(j,c):
    rules=j.get('pronunciations')
    if not rules:return {}
    return {m[0]:rules[m[0]] for m in pattern(tuple(rules)).finditer(j['text'],c['start'],c['end'])}

