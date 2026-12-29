from scriptbook import *
def fresh(text):
    j=project(text)
    j['cast']={'A':role('旁白',next(iter(voices()),''))}
    return j

def choose(r,v):
    if r['voice']==v and r.get('mode'):return
    r['voice']=v
    japanese=('日语' in v)
    source=voices().get(v)
    if source and source.with_suffix('.lang').is_file():
        japanese=source.with_suffix('.lang').read_text('utf8').strip()=='日语'
    r['mode']='目标语适配' if japanese and r['lang']=='中文' else '直接 ICL'

