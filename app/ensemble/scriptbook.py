"""原文只保存一次。复用 Huashuo 的对白切分和覆盖校验。"""
import re,json,hashlib,uuid
import book as b,quality
from huashuo import huaben as hb,dialogue
from huashuo.workdir import write_json_atomic,write_text_atomic
from voiceset import HERE,voices
from pathlib import Path

ROOT=b.HOME/'多角色作品'
TYPES={'chapter':'章节','heading':'标题','narration':'旁白','dialogue':'对白','break':'停顿','skip':'略过'}
def digest(value):
    return hb.sha256_text(json.dumps(value,ensure_ascii=False,sort_keys=True))
def role(name,voice=''):
    return dict(name=name,aliases=[],voice=voice,styles={},lang='中文',speed=20,sampling=quality.params(dict(temperature=.70,top_p=.80,top_k=25,penalty=1.08)))
def actor(u,j):
    return j['cast'][u['role']]
def slice_of(j,u):
    return j['text'][u['a']:u['b']]
def key_of(t,a,z):
    return f'{hb.sha256_text(t)[:16]}-{a}-{z}'
def parse(text):
    blocks=[]
    for m in re.finditer(r'[^\n]+',text):
        s=m[0]
        if not s.strip():continue
        kind='chapter' if re.match(r'^\s*第[〇零一二三四五六七八九十百千两0-9]+[卷章节回部]',s) else 'narration'
        blocks.append(dict(id=str(m.start()),src=list(m.span()),type=kind,text=s))
    return hb.Script(dict(type='huaben',version=1,text_sha256=hb.sha256_text(text)),dialogue.split_blocks(blocks,'zh'))
def project(t,script=None):
    if not t.strip():raise ValueError('正文为空')
    source=script or parse(t)
    problems=[x for x in hb.check(source,t) if x.code!='I6']
    if problems:raise ValueError('话本与原文不一致，请使用对应 text.txt。'+str(problems[0])[:120])
    cast={'A':role('旁白',''),'B':role('林夏',''),'C':role('周远')}
    j=dict(format='tinglan.cast.1',text=t,sha=hb.sha256_text(t),units=[],cast=cast,view='A',takes={},revision=0)
    cursor=0
    chapter=0
    for block in source.blocks:
        if 'src' not in block or not block['src'] or block.get('say') or block['type'] not in TYPES:
            raise ValueError('仅支持有原文范围、没有改写读音的基础话本。请使用 TXT 或校正话本。')
        a,z=block['src']
        if z<=a:raise ValueError('空话本区间')
        kind=block['type']
        if kind=='chapter':chapter+=1
        if kind=='skip':kind='narration';block=dict(block,verify_skip=True)
        if not b.spoken_text(t[a:z]):kind='break'
        sp=block.get('speaker','unknown')
        if kind=='dialogue' and sp!='unknown' and sp not in cast:
            if not isinstance(sp,str) or not sp:raise ValueError('角色 ID 无效')
            cast[sp]=role(sp)
        who=sp if kind=='dialogue' else 'A'
        # 将上游省去的空白归还到相邻区间。原文中同句复现依靠坐标区分。
        if j['units']:j['units'][-1]['b']=a
        j['units'].append(dict(a=a if j['units'] else 0,b=z,kind=kind,chapter=chapter,role=who,
            emotion='默认',review=who=='unknown' or bool(block.get('verify_skip')) or (kind=='dialogue' and (t[a:z].strip()[-1] not in '”」』"' or sum(t[a:z].count(c) for c in '“「『')>1)),lock=False,skip=''))
    if not j['units']:raise ValueError('没有可用单元')
    j['units'][-1]['b']=len(t)
    for u in j['units']:u['id']=f"{j['sha'][:16]}-{u['a']}-{u['b']}"
    validate(j)
    return j
def validate(j):
    t=j['text']
    if j['format']!='tinglan.cast.1' or j['sha']!=hb.sha256_text(t):raise ValueError('原文校验失败')
    pos=0
    prefixes={j['sha'][:16]:len(t)}
    for key,z in j.get('prefix_history',{}).items():
        if not 0<z<len(t) or hb.sha256_text(t[:z])[:16]!=key:raise ValueError('旧卷原文校验失败')
        prefixes[key]=z
    for u in j['units']:
        key=u['id'][:16]
        if u['a']!=pos or not pos<u['b']<=prefixes.get(key,0) or u['id']!=f"{key}-{pos}-{u['b']}":raise ValueError('单元不连续或 ID 已失效')
        if u['role']!='unknown' and u['role'] not in j['cast']:raise ValueError('角色不存在')
        pos=u['b']
    if pos!=len(t):raise ValueError('末尾内容缺失')
def save(path,j):
    validate(j)
    write_json_atomic(path/'project.json',j)
def create(folder,j):
    b.safe_dir(folder).mkdir(parents=True)
    (folder/'cache').mkdir()
    write_text_atomic(folder/'source.txt',j['text'])
    save(folder,j)
def load(path):
    j=json.loads((path/'project.json').read_text('utf-8-sig'))
    validate(j)
    if (path/'source.txt').read_text('utf8')!=j['text']:raise ValueError('项目原文已变化，请重新导入')
    return j
def suggest(j):
    pairs=[(a,k) for k,r in j['cast'].items() for a in [r['name']]+r['aliases'] if a]
    for i,u in enumerate(j['units']):
        if u['lock'] or u['skip']:continue
        if u['kind']=='narration':
            u['role']=j['view']
        if u['kind']!='dialogue' or u['role']!='unknown':continue
        # 只读取本句与引号相邻的提示，避免下一段的说话人覆盖上一段。
        t=j['text']
        start=u['a']+len(slice_of(j,u))-len(slice_of(j,u).lstrip())
        end=u['a']+len(slice_of(j,u).rstrip())
        before=re.split(r'[\n。！？“”「」『』]',t[max(0,start-32):start])[-1].strip()
        after=re.split(r'[\n。！？“”「」『』]',t[end:end+32])[0].strip()
        found={k for name,k in pairs if re.search(re.escape(name)+r'[^，,：:]{0,6}(?:说|问|道|答|喊|叫)[：:,，]?$',before)
               or re.match(re.escape(name)+r'[^，,：:]{0,4}(?:说|道|答|喊|问)',after)}
        if not found and before.endswith(('，',',')):
            found={k for name,k in pairs if before.startswith(name) and len(before)<=18}
        if len(found)==1:u.update(role=found.pop(),review=True)
def labels(j):
    return [dict(unit_id=u['id'],role_id=u['role'],emotion=u['emotion'],needs_review=u['review']) for u in j['units'] if not u['skip'] and u['kind']!='break']
def export_labels(folder,j):
    rows=labels(j)
    write_json_atomic(folder/'标签模板.json',rows)
    write_json_atomic(folder/'标注输入.json',dict(source=j['sha'],roles={k:[v['name']]+v['aliases'] for k,v in j['cast'].items()},units=[dict(unit_id=u['id'],text=slice_of(j,u),kind=u['kind'],chapter=u['chapter']) for u in j['units'] if not u['skip'] and u['kind']!='break']))
def apply_tags(j,rows):
    if not isinstance(rows,list) or not rows:raise ValueError('需要非空 JSON 标签数组')
    allowed={r['unit_id'] for r in labels(j)}
    seen=set()
    for r in rows:
        if (not isinstance(r,dict) or set(r)!={'unit_id','role_id','emotion','needs_review'} or
            r['unit_id'] not in allowed or r['unit_id'] in seen or
            r['role_id'] not in [*j['cast'],'unknown'] or type(r['needs_review'])!=bool or
            not isinstance(r['emotion'],str) or not 0<len(r['emotion'])<=32):raise ValueError('标签字段、角色或单元 ID 无效，含重复或越界项。未写入。')
        seen.add(r['unit_id'])
    byid={r['unit_id']:r for r in rows}
    changed=0
    for u in j['units']:
        r=byid.get(u['id'])
        if not r or u['lock']:continue
        old=dict(u)
        u.update(role=r['role_id'],emotion=r['emotion'],review=r['needs_review'] or r['role_id']=='unknown')
        changed+=u!=old
    return changed,len(allowed-seen)
def example():
    j=project((HERE/'站台的灯.txt').read_text('utf8'))
    j['cast']['B']['aliases']=['小夏']
    j['cast']['C']['aliases']=['阿远']
    for u in j['units']:
        if u['kind']=='dialogue':
            who=next((v for key,v in [('你看见','B'),('看见了','C'),('它刚','C'),('别急','B'),('我数','B'),('好。','C'),('谁在','A'),('原来','B')] if key in slice_of(j,u)),None)
            if not who:raise ValueError('示例对白变动')
            u.update(role=who,review=False,lock=True)
        if slice_of(j,u).strip().startswith('我把钥匙'):u.update(role='C',lock=True)
    return j

