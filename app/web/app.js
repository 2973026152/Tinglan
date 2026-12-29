
const $=id=>document.getElementById(id), a=$('audio'),  dlg=$('modal')
const navs=['配音工作台','章节管理','角色选角','制作队列','复听与修复','成品导出','项目库','音色库','偏好设置','声音微调'], glyphs=['waveform','book-open','users','stack','headphones','export','folder','vinyl-record','gear-six','sliders-horizontal']
const esc=v=>String(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const pad=n=>String(Math.floor(n)).padStart(2,'0'),tm=n=>(n>=3600?pad(n/3600)+':':'')+pad(n%3600/60)+':'+pad(n%60)
const btn=(cmd,t,ic='',cls='',title='',extra='')=>`<button type="button" data-act="${cmd}" class="${cls}" ${title?`title="${esc(title)}" aria-label="${esc(title)}"`:''} ${extra}>${ic?ico(ic,cls.includes('linePlay')?13:18):''}${t}</button>`
const ib=(cmd,ic,t,cls='',ex='')=>btn(cmd,'',ic,'icon '+cls,t,ex)
const sel=(id,l,v,t)=>`<select aria-label="${t}" id="${id}">${l.map((n,i)=>`<option value="${i}" ${i==v?'selected':''}>${esc(n)}</option>`).join('')}</select>`
const tag=(s,c='')=>`<span class="tag ${c}">${s}</span>`, info=(t,m='')=>`<div class="grow"><b>${t}</b>${m?`<small>${m}</small>`:''}</div>`, card=s=>`<section class="card">${s}</section>`, item=(...s)=>`<div class="item">${s.join('')}</div>`
function notice(s){$('toast').textContent=s;$('toast').className='show';clearTimeout(tmr);tmr=setTimeout(()=>$('toast').className='',3100)}
function modal(title,body,ok='知道了',cmd='close'){
 dlg.innerHTML=`<div class="spread"><h2>${title}</h2>${ib('close','x','关闭')}</div><div class="body">${body}</div>${ok?`<div class="foot">${cmd!=='close'?btn('close','取消'):''}${btn(cmd,ok,'','primary')}</div>`:''}`
 if(!dlg.open)dlg.showModal();dlg.scrollTop=0
}
function page(t,s,b=''){return `<div class="heading spread"><div><h1>${t}</h1><p>${s}</p></div>${b}</div>`}
const host=window.chrome.webview, tickets=new Map(), wire=s=>host.postMessage(s)
let seq=0,tmr,B=[],V=[],projects=[],P=null,C=[],L=[],langs=[],chapter=1,done=false,canRevert=false,idx=0,view=7,ins=true,filter=0,search='',voiceSearch='',work='',ab=[],abLang='中文',abOn=false,grouping=false,interval=30,outputs=[true,false,false],job=null,follow=true,localsize=16,selectedVoice=-1,gen=0,waiting=false,volume=.75,tempo=1,src=null,until=null
const send=(cmd,d={})=>new Promise((ok,no)=>{let id=++seq;tickets.set(id,{ok,no});wire(JSON.stringify({id,cmd,d}))})
host.addEventListener('message',e=>{const {id,data,error}=e.data,p=tickets.get(id);if(!p)return;tickets.delete(id);error?p.no(Error(error)):p.ok(data)})
const route=()=>({name:P?.name,chapter,key:C[chapter-1]?.key,rev:P?.rev})
const rpc=(cmd,d={})=>send(cmd,{...route(),...d})
const inTask=()=>job?.state==='busy'
const empty=s=>`<div class="empty">${esc(s)}</div>`
const displayErr=e=>{console.error(e);modal('操作未完成',`<p>${esc(e.message||e)}</p>`)}
window.addEventListener('unhandledrejection',e=>{e.preventDefault();displayErr(e.reason)})
window.addEventListener('error',e=>displayErr(e.error||e.message))
const field=(t,s)=>`<label class="field"><span>${t}</span>${s}</label>`
const byVoice=k=>B.find(x=>x.id===k)
const count=()=>C.filter(c=>c.state==='完成').length
const failed=c=>['失败','待处理','待修复'].includes(c.state)
const character=l=>['narration','chapter','heading'].includes(l.kind)?'旁白':l.name
const ink=l=>color(['narration','chapter','heading'].includes(l.kind)?'旁白':l.name||'待确认')
function face(v,size=44){
 const style=`width:${size}px;height:${size}px;`
 if(!v||v.tile<0&&!v.custom)return `<span class="avatar letter" style="${style}">${esc(v?.name[0]||'音')}</span>`
 let bg=v.custom?`background-image:url(data:image/png;base64,${v.custom});background-size:cover`:`background-position:${(v.tile%6)*20}% ${Math.floor(v.tile/6)*100/3}%`
 return `<span class="avatar portrait" style="${style+bg}"></span>`
}
function side(){
 let link=i=>btn('go:'+i,navs[i]+(i===4&&P?.marks.length?`<span class="counter">${P.marks.length}</span>`:i===3&&inTask()?`<span class="counter"><i class="dot"></i></span>`:''),glyphs[i],'navitem '+(view===i?'active':''),navs[i]+'  Alt+'+(i+1))
 let title=P?.name.split('·')||['选择项目']
 $('nav').innerHTML=`<div class="brand drag"><strong>听澜</strong><span>4.5</span></div><button class="cover" data-act="go:6" title="打开项目库">${cover()}<div><small>${esc(title.length>2?title.at(-2):'当前项目')}</small><div class="spread"><strong class="cut">${esc(title.at(-1))}</strong>${ico('caret-down',15)}</div></div></button>
 <div class="section">工作空间</div>${[0,1,2,3,4,5].map(link).join('')}<div class="section">资源</div>${link(6)+link(7)+link(9)}<div class="grow"></div>${link(8)}
 <div class="machine"><div class="spread"><b>制作进度</b><span>${count()} / ${C.length} 章</span></div><div class="progress"><div style="width:${100*count()/(C.length||1)}%"></div></div><div class="quiet">Qwen3-TTS　·　24 kHz</div></div>`
 $('top').innerHTML=`${ib('nav','sidebar','导航','mobile')}<div class="row grow drag">${ico('book-open',21)}<span class="title cut">${esc(P?.name||'听澜')}</span></div>${btn('go:5','导出','export','outline')}${btn('make',inTask()?'查看队列':'开始制作','play!','primary')}<span class="divider"></span><div class="window">${ib('min','minus','最小化')}${ib('max','square','最大化或还原')}${ib('closeApp','x','关闭窗口')}</div>`
}
async function project(name){
 if(!name)return
 let p=await send('open',{name});if(P?.name!==name){unload();chapter=1;idx=0;L=[]}
 P=p;C=p.chapters;chapter=Math.min(chapter,C.length)||1
}
async function readChapter(num=chapter,focus=null){
 let target=C[num-1];if(!target)return
 let data=await rpc('script',{chapter:num,key:target.key})
 if(src?.kind==='chapter'&&src.key!==target.key)unload()
 done=data.done;L=data.lines;canRevert=data.revert;idx=focus?Math.max(0,L.findIndex(l=>l.ids.includes(focus))):num===chapter?Math.min(idx,L.length-1):0
 chapter=num;filter=0;search=''
}
async function go(i,reset=true){
 if(dlg.open)dlg.close()
 $('shell').classList.remove('open')
 if(i===6)await libraryOp('list')
 if(i===0&&!P)S.mode=true
 if(i<6&&!P&&i!==0&&i!==3)i=6
 if((i===0&&!S.mode||i===4)&&!L.length)await readChapter()
 if(!i&&!S.mode&&done&&L[idx]&&!src)await cue(idx,false,false)
 view=i;paint(reset)
}
function paint(reset=true){
 let scroll=reset?0:document.querySelector('.page,.script')?.scrollTop||0
 side()
 if(view===3&&job?.single){
 $('top').querySelector('.title').textContent=job.name
 $('top').querySelector('[data-act="go:5"]').remove()
 $('top').querySelector('[data-act="make"]').outerHTML=sb('back','返回工作区','arrow-left')
 }
 if(view===9){
 $('top').querySelector('.title').textContent='声音微调'
 $('top').querySelector('[data-act="go:5"]').remove()
 $('top').querySelector('[data-act="make"]').outerHTML=btn('go:3','制作队列','stack','outline')
 }
 if(view===0&&S.mode){singlePage();soloEditor();return}
 if(view===0){editor();$('center').insertAdjacentHTML('afterbegin',modeBar());if(reset)$('line'+idx)?.scrollIntoView({block:'nearest'})}
 else $('main').innerHTML=`<div class="page scroll"><div>${[null,chapters,cast,queue,marks,exportPage,books,voices,settings,tuning][view]()}</div></div>`
 if(!reset)document.querySelector('.page,.script').scrollTop=scroll
}
function voices(){
 let games=[...new Set(B.map(v=>v.game))]
 return `<div class="heading spread"><div class="row"><h1>音色库</h1>${tag(B.length+' 个预设')}</div><div class="row controls">${ib('refreshV','arrows-clockwise','刷新共享声纹库')}${btn('ab','同句 A/B','arrows-left-right',abOn?'primary':'outline')}${ac('new','克隆音色','plus','primary')}</div></div>
 <div class="spread filters"><div class="row"><div class="searchBox">${ico('magnifying-glass',17)}<input type="search" aria-label="搜索音色" id="vsearch" value="${esc(voiceSearch)}" placeholder="搜索角色或作品"></div>${sel('work',['全部作品',...games],games.indexOf(work)+1,'按作品筛选')}</div>${assetTabs()}</div>
 ${abOn?comparison():''}<div id="voicelist" class="tiles">${voiceList()}</div>`
}
function voiceList(){
 return B.map((v,i)=>{
 if(subset===2?!v.archived:(v.archived||subset===1&&!v.favorite))return ''
 if(work&&v.game!==work||!(v.name+v.game+v.id).toLowerCase().includes(voiceSearch.trim().toLowerCase()))return ''
 const original=v.src.includes('原声'),adapt=v.src.filter(x=>x!=='原声'),m=ab.indexOf(i),tint=['#f1f0ff','#fff2e7','#f0edfb','#ebf4ff','#ffedf6','#f9f0ee'][(v.tile+6)%6]
 let playing=src?.kind==='voice'&&src.id===v.id
 let listen=type=>{let on=playing&&src.type===type&&!a.paused;return btn(`listen:${i}:${type}`,type==='原声'?`${v.lang}原声`:type==='合成参考'?type:type+'适配',on?'pause!':'play!',`listen ${type==='原声'?'orig':''} ${on?'onAir':''}`,type==='原声'?'播放原始参考录音':'播放已缓存的合成校准句')}
 return `<section class="voiceCard ${m>=0&&abOn?'picked':''} ${playing?'current':''}" style="--tintVoice:${tint}">
 <div class="row"><button class="imgbtn" data-act="portrait:${i}" title="更换${esc(v.name)}头像">${face(v,72)}</button>
 <div class="grow"><h3>${esc(v.name)}</h3><div class="quiet subline cut" title="${esc(v.game)}">${esc(v.game)}</div><div class="lang">${esc(v.lang)}参考${v.desc?' · '+esc(v.desc):''}</div></div>
 ${abOn?btn('pair:'+i,m>=0?'AB'[m]:'+','','pairButton '+(m>=0?'selected':''),'加入同句对比',v.src.includes(abLang)?'':'disabled'):ib('detail:'+i,'dots-three','管理音色','details')}</div>
 <div class="samples">${original?listen('原声'):`<span class="missing">${v.desc==='本地中文 ICL'?'仅合成 ICL':'原声缺失'}</span>`}${adapt.map(listen).join('')||'<span class="missing">适配未准备</span>'}</div></section>`
 }).join('')||empty(B.length?'未找到匹配的音色':'音色库为空，点击右上角「克隆音色」导入已获授权的录音。')
}
function comparison(){
 let available=langs.filter(l=>B.filter(v=>v.src.includes(l)).length>1)
 return `<section class="card compare">${item(info('同句对比','选择两张卡片，用同一条适配校准句对比音色。'),sel('abLang',available,available.indexOf(abLang),'对比语言'),...[0,1].map(j=>btn('listen:'+ab[j]+':'+abLang,'AB'[j]+'　'+esc(B[ab[j]]?.name||'待选择'),'play!',j?'outline':'primary','',ab[j]===undefined?'disabled':'')))}</section>`
}
function refreshVoices(){if($('voicelist'))$('voicelist').innerHTML=voiceList()}
function transport(){
 $('player').innerHTML=`<div class="transport">${ib('prev','skip-back!','上一段')}${btn('play','','play!','play','播放 / 暂停')}${ib('next','skip-forward!','下一段')}<span class="time"><b id="now">00:00</b> / <span id="len">00:00</span></span><div class="grow"></div><div id="playing" class="row">${ico('headphones')}请选择试听音源</div><div class="grow"></div>${sel('tempo',['0.8×','0.9×','1.0×','1.1×','1.2×','1.5×','2.0×'],2,'播放倍速')}${ib('mute','speaker-high','切换静音')}<input type="range" aria-label="音量" id="volume" class="level" value="75"><small id="vol">75%</small>${ib('fold','caret-down','折叠播放器','fold','aria-expanded="true"')}</div>
 <div class="wave" role="slider" tabindex="0" aria-label="波形进度"><canvas></canvas><div class="needle" hidden></div></div>`
 a.volume=volume
 const wave=document.querySelector('.wave')
 new ResizeObserver(draw).observe(wave)
 function seek(e){if(src){let rect=wave.getBoundingClientRect();if(src.live)return liveCommand({at:src.duration*(e.clientX-rect.left)/rect.width});until=null;a.currentTime=Math.max(0,Math.min(src.duration,(e.clientX-rect.left)/rect.width*src.duration));sync()}}
 wave.onpointerdown=e=>{wave.setPointerCapture(e.pointerId);seek(e)}
 wave.onpointermove=e=>{if(wave.hasPointerCapture(e.pointerId))seek(e)}
 wave.onkeydown=e=>{if(src&&e.key.startsWith('Arrow')){if(src.live)return liveCommand({at:src.t+(e.key==='ArrowLeft'?-5:5)});until=null;a.currentTime=Math.max(0,a.currentTime+(e.key==='ArrowLeft'?-5:5))}}
 a.onplay=a.onpause=()=>{document.querySelector('.play').innerHTML=ico(a.paused?'play!':'pause!',20);refreshVoices();sync();if(!a.paused)frame()}
 a.ontimeupdate=sync
 a.onended=()=>{until=null;sync()}
 a.onerror=()=>{if(src)notice('音频无法读取，请刷新或检查原文件')}
}
function draw(){
 let canvas=document.querySelector('canvas'),w=canvas.clientWidth,h=canvas.clientHeight,dpr=devicePixelRatio,ctx=canvas.getContext('2d')
 canvas.width=w*dpr;canvas.height=h*dpr;ctx.scale(dpr,dpr)
 if(!src?.duration||!src.wave.length)return
 const mini=$('workspace').classList.contains('capsule')
 let {duration,wave}=src
 let step=[.5,1,2,5,10,15,30,60,120,300,600,1200,3600].find(n=>duration/n<w/83)||3600
 ctx.font='11px Segoe UI';ctx.fillStyle='#73798d'
 if(!mini)for(let t=0;t<duration;t+=step){let x=t/duration*w;if(x<w-35)ctx.fillText(tm(t),x,11);ctx.fillRect(x,15,1,3)}
 ctx.lineWidth=2.45;ctx.lineCap='round'
 let peak=Math.max(1,...wave),pos=0
 for(let x=2;x<w-1;x+=4){
 let p=Math.floor(x/w*wave.length),m=Math.max(0,...wave.slice(p,Math.ceil((x+4)*wave.length/w)))
 let length=Math.pow(m/peak,.6)*(h-(mini?4:24))*.5,y=(h+(mini?0:20))*.5
 if(src.kind==='chapter'){
 while(pos+1<L.length&&L[pos+1].start<=x/w*duration)pos++
 ctx.strokeStyle=ink(L[pos])[5]
 }else ctx.strokeStyle=src.type==='原声'?'#7056da':src.kind==='voice'?'#208d88':'#bd6b9e'
 if(length){ctx.beginPath();ctx.moveTo(x,y-length);ctx.lineTo(x,y+length);ctx.stroke()}
 }
}
let raf=0
function frame(){cancelAnimationFrame(raf);sync();if(!a.paused)raf=requestAnimationFrame(frame)}
function sync(){
 let t=src?.live?src.t:(a.currentTime||0),needle=document.querySelector('.needle')
 needle.hidden=!src?.duration
 $('now').textContent=tm(t);$('len').textContent=tm(src?.duration||0)
 if(!src){document.querySelector('.play').innerHTML=ico('play!',20);delete $('playing').dataset.line;$('playing').textContent='请选择试听音源';return}
 needle.style.left=100*Math.min(t/(src.duration||1),1)+'%'
 let wave=needle.parentNode;wave.setAttribute('aria-valuenow',t);wave.setAttribute('aria-valuemax',src.duration)
 if(until!==null&&t>=until-.01){until=null;a.pause();a.currentTime=L[idx].start;return}
 if(src.kind==='chapter'){
 const i=Math.max(0,L.findLastIndex(l=>l.start<=t+.0001))
 if(i!==idx&&!dlg.open){idx=i;focusLine()}
 let l=L[i];if(l&&$('playing').dataset.line!==String(i)){$('playing').dataset.line=i;$('playing').innerHTML=`<b style="color:${ink(l)[3]}">${esc(character(l))}</b><span class="quiet small cut">${esc(C[chapter-1].title)}</span>`}
 }else if($('playing').dataset.line!==src.file){$('playing').dataset.line=src.file;$('playing').innerHTML=`<b class="accent">${esc(src.name)}</b><span class="small quiet">${esc(src.label)}</span>`}
}
function unload(){if(src?.live){single('live',{close:true});document.querySelector('.play').innerHTML=ico('play!',20)}++gen;a.pause();until=null;src=null;a.removeAttribute('src');a.load();draw();sync();refreshVoices()}
async function changeSound(cmd,data,attr,autoplay=true,offset=0,stopAt=null){
 unload();let n=gen
 let wav=await rpc(cmd,data);if(n!==gen)return
 src={...wav,...attr};a.src='https://audio.tinglan.test/'+wav.file
 a.playbackRate=tempo;a.currentTime=offset;until=stopAt;draw();sync()
 if(autoplay)await play()
}
async function play(){let n=gen;try{await a.play()}catch(e){if(gen===n&&e.name!=='AbortError')throw e}}
async function listen(i,type){
 let v=B[i];if(!v?.src.includes(type))return
 if(src?.kind==='voice'&&src.id===v.id&&src.type===type){if(!a.paused)a.pause();else await play();return}
 await changeSound('voice',{id:v.id,type},{kind:'voice',id:v.id,type,name:v.name,label:type==='原声'?v.lang+'原声':type==='合成参考'?type:type+'适配 · 合成'})
}
async function cue(i,autoplay=true,isolate=true){
 if(!L[i])return
 const start=L[i].start,stop=isolate?L[i].end:null
 idx=i;focusLine()
 if(!done){if(!a.paused)a.pause();return}
 if(src?.kind!=='chapter'||src.key!==C[chapter-1].key){
 await changeSound('audio',{},{kind:'chapter',key:C[chapter-1].key},autoplay,start,stop)
 }else{a.pause();until=stop;a.currentTime=start;sync();if(autoplay)await play()}
}
async function step(k){
 if(src?.kind==='voice'){
 let list=B.filter(v=>v.src.includes(src.type)),i=list.findIndex(v=>v.id===src.id)
 return listen(B.indexOf(list[(i+k+list.length)%list.length]),src.type)
 }
 if(!L.length)await readChapter()
 return cue(Math.max(0,Math.min(L.length-1,idx+k)),true,false)
}
function editor(){
 $('main').innerHTML=`<section id="center"><div class="bar"><h2>台词脚本</h2>${P.pending.length?ib('flow:prev','caret-left','上一条待确认')+fb('next','待确认 '+P.pending.length,'caret-right','accent'):''}${btn('go:1',esc(C[chapter-1]?.title||'选择章节')+ico('caret-down',13),'','pickChapter cut')}<div class="grow"></div><div class="seg">${['全部','对白','旁白','待确认'].map((s,i)=>btn('filter:'+i,s,'',filter===i?'on':'')).join('')}</div>${ib('search','magnifying-glass','搜索')}${ins?'':ib('inspect','sidebar-simple','片段设置')}</div>
 <div class="searchLine" ${search?'':'hidden'}><input id="find" type="search" placeholder="搜索角色或正文" value="${esc(search)}"></div>
 ${done?'':`<div class="alert">${esc(C[chapter-1].err||'本章还没有当前版本的成品。')}${btn('single:'+chapter,'制作本章','','accent')}</div>`}
 <div class="script scroll" id="list"></div></section><aside id="inspector" class="scroll" ${ins?'':'hidden'}></aside>`
 rows();inspect()
}
const marked=l=>P.marks.some(m=>l.ids.includes(m.id))
function rows(){
 $('list').innerHTML=L.map((l,i)=>{
 if((filter===3&&!l.review)||(filter===1&&l.kind!=='dialogue')||(filter===2&&l.kind!=='narration')||!(l.text+character(l)).includes(search))return ''
 return `<article id="line${i}" class="cue ${i===idx?'focus':''}" data-act="pick:${i}" tabindex="0">
 ${character(l)==='旁白'?`<span class="avatar letter">${ico('waveform',23)}</span>`:face(byVoice(l.voice),37)}
 <div class="grow"><div class="spread"><div class="row"><strong style="color:${ink(l)[3]}">${esc(character(l))}</strong>${l.skip?tag('已跳过'):l.review?tag('待确认','warm'):l.issues?tag('复听提示','warm'):''}</div><div class="row actions">${ib('mark:'+i,marked(l)?'bookmark-simple!':'bookmark-simple','标记复听','marker '+(marked(l)?'saved':''))}${done?`<span class="time">${tm(l.start)}</span>${ib('solo:'+i,'play!','单段试听','linePlay')}`:''}</div></div><p>${esc(l.text.trim()||'换行')}</p></div></article>`
 }).join('')||empty('没有相关台词')
}
function focusLine(){
 if(view!==0||!$('list'))return
 document.querySelector('.cue.focus')?.classList.remove('focus')
 const el=$('line'+idx);el?.classList.add('focus');if(follow)el?.scrollIntoView({block:'nearest'});inspect()
}
function inspect(){
 if(!$('inspector'))return
 let l=L[idx],r=P.roles.find(v=>v.id===l?.role),v=byVoice(l?.voice)
 if(!l){$('inspector').innerHTML='';return}
 $('inspector').innerHTML=`<div class="spread"><h2>片段设置</h2>${ib('inspect','sidebar-simple','收起设置')}</div>
 ${l.review?'<div class="row controls45">'+(r?fb('confirm','确认并继续','check','primary'):btn('role','指定角色','plus','primary'))+fb('next','下一条')+'</div>':''}
 <div class="panel">${field('当前角色',btn('role',`<span class="grow cut">${esc(l.name)}</span>`+ico('caret-down',15),'','slot outline'))}
 <div class="field"><div class="spread">绑定音色${btn('binding',r?'更换':'分配角色','','accent small')}</div>
 <div class="voice row">${face(v,48)}${info(esc(v?.name||'待分配'),esc(v?.game||''))}${v?.src.includes('原声')?ib('listen:'+B.indexOf(v)+':原声','play!','听参考原声'):''}</div></div></div>
 <div class="panel">${item(info('角色语速'),`<b class="accent">${((r?.speed||20)/20).toFixed(2)} ×</b>`)}${item(info('情绪标签'),esc(l.emotion))}${item(info('朗读语言'),esc(r?.lang||'—'))}
 ${r?btn('binding','调整角色音色与语速','sliders-horizontal','outline wide'):''}</div>
 <div class="fixedActions">${btn('retake','局部重读','arrows-clockwise','wide rightBtn','',done?'':'disabled')}${btn('mark:'+idx,marked(l)?'取消复听标记':'标记复听',marked(l)?'bookmark-simple!':'bookmark-simple','wide quiet')}${canRevert?btn('revert','恢复上次重读前版本','','wide accent'):''}</div>`
}
function chapters(){
 return page('章节管理',`${count()} / ${C.length} 章已完成`,(P.pending.length?fb('next','待确认 '+P.pending.length,'caret-right'):'')+advButton('append','追加章节…','plus')+btn('refresh','刷新','arrows-clockwise','outline'))+
 card(C.map((c,i)=>item(`<span class="time">${pad(i+1)}</span>`,info(esc(c.title),esc(c.err)),tag(c.state,failed(c)?'warm':c.state==='完成'?'ok':''),`<span class="time">${c.duration?tm(c.duration):'—'}</span>`,btn('chapter:'+c.num,failed(c)?'进入修复':'打开','','accent'),c.state==='完成'?ib('hear:'+c.num,'play!','播放本章'):ib('single:'+c.num,'arrow-clockwise','制作本章'))).join(''))
}
const cast=cast45,books=books45
function marks(){
 return page('复听与修复',`${P.marks.length} 条人工标记　·　当前章 ${L.filter(l=>l.issues).length} 处声学提示`)+
 card(P.marks.map((m,i)=>item(info(esc(C[m.chapter-1]?.title||'章节已变动'),esc(m.text)),btn('locate:'+i,'定位','','outline'),ib('unmark:'+i,'check','移出清单'))).join('')||empty('在工作台按 M 添加复听标记'))+
 card(L.map((l,i)=>l.issues?item(info(esc(l.name),esc(l.text.slice(0,70))),btn('problem:'+i,'试听与修复','','outline')):'').join(''))
}
function settings(){
 return page('偏好设置','当前窗口')+card(item(info('听澜 4.5 · 本地独立版','Qwen3-TTS 1.7B Base Q8_0　·　CUDA　·　24 kHz')))+card(item(info('台词字号'),sel('size',['小','标准','大','特大'],(localsize-14)/2,'字号'))+item(info('播放跟随'),`<input type="checkbox" id="follow" ${follow?'checked':''}>`)+item(info('键盘','空格播放或暂停，M 标记复听，F8 局部重读，Alt + 1 至 9 切页。')))
}
const exportNames=['分章 MP3 与字幕','整书 M4B','智能分集']
const opts=()=>({outputs,minutes:interval,byCount:grouping})
function exportPage(){
 return page('成品导出','使用已有缓存，缺失时停止并提示。',btn('export','从缓存导出','export','primary'))+
 card(exportNames.map((n,i)=>item(`<input id="out${i}" type="checkbox" ${outputs[i]?'checked':''}>`,ico(['files','books','stack'][i],23),info(`<label for="out${i}">${n}</label>`,['每章 MP3、SRT、LRC','全卷独立封装，包含章节索引','按自然段收尾，每集附同名 SRT、LRC'][i]))).join(''))+
 card(item(info('分集方式'),sel('grouping',['按时长','按章节'],+grouping,'分集方式'))+
 item(info(grouping?'每集章节数':'目标时长（分钟）'),`<input type="number" id="interval" min="1" max="600" value="${interval}" style="width:88px">`,btn('preview','预览分集','','outline'))+
 item(info('仅补导分集字幕','按上方参数核验已有分集，保留原音频。'),btn('subs','补导 SRT 与 LRC','','outline')))+
 card(item(info('离线精对齐','CPU 按需运行，保留原 SRT。'),advButton('align','选择配音…')))+btn('folder','打开项目目录','folder-open','outline')
}
function queue(){
 if(job?.asset)return assetQueue()
 if(job?.single)return singleQueue()
 if(!P)return empty('暂无制作任务')
 let active=job&&job.name===P.name
 return page('制作队列',`${count()} / ${C.length} 章已完成，已完成的缓存可直接续用。`,btn('refresh','刷新','arrows-clockwise','outline'))+
 (active?`<section class="card pad"><div class="spread"><b id="msg">${esc(job.msg)}</b>${tag(({busy:'进行中',stop:'已停止',error:'失败',ok:'已完成'})[job.state],job.state==='error'?'warm':'')}</div><div class="progress"><div id="meter" style="width:${Math.min(100,100*job.i/job.total)}%"></div></div><div class="row">${inTask()&&job.action==='align'?'CPU 离线处理':inTask()?btn('stop','停止并保留进度','stop!','outline'):job.outcome==='retake'?btn('candidate','试听候选','play!','outline')+btn('before','听原版','play!','outline')+btn('replace','采用候选…','check','primary'):job.path?btn('result','查看目录','folder','outline'):btn('make','选择范围续跑','play!','outline')}</div></section>`:'')+
 card(C.map(c=>item(`<span class="time">${pad(c.num)}</span>`,info(esc(c.title),esc(c.err)),tag(c.state,failed(c)?'warm':c.state==='完成'?'ok':''),btn('chapter:'+c.num,failed(c)?'进入修复':'查看','caret-right','outline'))).join(''))
}
async function start(action,extra={}){
 if(inTask()||waiting)return
 let args={action,keys:C.map(c=>c.key),...opts(),...extra}
 dlg.close();unload();waiting=true;wire('busy')
 try{job=await rpc('start',args);await go(3);setTimeout(poll,500)}
 catch(e){wire('idle');throw e}finally{waiting=false}
}
async function poll(){
 job=await send('status')
 if(inTask()){
 if(!job.single&&job.progress&&job.name===P?.name&&job.progress.some(([s],i)=>s&&C[i]?.state!==s)){
 job.progress.forEach(([s,err],i)=>{if(C[i]&&s){C[i].state=s;C[i].err=err}})
 if(view===3||view===1)paint(false);else side()
 }
 if($('msg')){$('msg').textContent=job.msg;$('meter').style.width=Math.min(100,job.i*100/job.total)+'%'}
 setTimeout(poll,750)
 }else{
 wire('idle');if(job.asset)return assetDone();if(job.single)return singleDone();await project(job.name);unload();await readChapter();paint(false)
 notice(job.state==='ok'?'任务已完成':job.msg)
 }
}
function make(num=0){
 if(inTask())return go(3)
 if(!P)return go(6)
 const list=C.map(c=>c.title)
 modal(num?'制作本章':'开始制作',field('制作方式',sel('path45',['精校制作 · 逐条确认','快速制作 · 保留原稿'],0,'制作方式'))+
 `<div id="mode45" class="quiet"></div><div id="backup45" hidden>${field('无可用音色时改用',sel('fallback45',B.map(v=>v.id),0,'兜底音色'))}</div>`+field('起始章节',sel('from',list,num?num-1:0,'开始'))+field('结束章节',sel('to',list,num?num-1:C.length-1,'结束'))+
 `<p class="clip">输出　${num?'分章 MP3 与字幕':exportNames.filter((_,i)=>outputs[i]).join('、')||'仅语音缓存'}</p><p>按章节串行制作，复用未变更的缓存。${C.filter(failed).length} 章有待处理项。</p>`,'开始 / 续跑',num?'runOne':'run')
 const show=()=>{const fast=+$('path45').value===1;$('backup45').hidden=!fast;$('mode45').textContent=fast?'按现有归属朗读，未知或未绑定角色使用兜底音色。有待处理项时生成独立副本。':'全书 '+P.pending.length+' 条待确认。遇到待确认项将定位到原文。'}
 $('path45').onchange=show;show()
}
function role(){
 const l=L[idx]
 modal('指定片段角色',`<p class="clip">${esc(l.text)}</p>`+field('角色',sel('role',P.roles.map(r=>r.name),P.roles.findIndex(r=>r.id===l.role),'角色'))+field('情绪标签',`<input id="mood" maxlength="32" value="${esc(l.emotion)}">`)+`<p class="quiet">只修改该段包含的 ${l.ids.length} 个原文单元。原成品保留，下次制作更新。</p>`,'保存归属','assign')
}
const binding=bind45
async function edit(d){
 let focus=L[idx]?.id
 P=await rpc('edit',d);C=P.chapters;unload();dlg.close();await readChapter(chapter,focus);paint(false);notice('已保存，重新制作时复用未变化的语音组')
}
async function openChapter(num,id,play=false){
 S.mode=false
 unload();await readChapter(num,id)
 if(!id){
  idx=done?0:Math.max(0,L.findIndex(l=>!l.skip&&(l.review||!byVoice(l.voice))))
 }
 await go(0);if(play)await cue(idx,true,false)
}
async function act(v){
 const [cmd,k,t]=v.split(':'),i=+k
 switch(cmd){
 case 'flow':return flowAction(k,t)
 case 'adv':return advancedMenu(k)
 case 'asset':return assetAction(k,t,v.split(':')[3])
 case 'fold':{
 const compact=$('workspace').classList.toggle('capsule')
 const button=document.querySelector('.fold')
 button.innerHTML=ico(compact?'caret-up':'caret-down',17)
 button.title=compact?'展开播放器':'折叠播放器'
 button.setAttribute('aria-label',button.title)
 button.setAttribute('aria-expanded',String(!compact))
 break}
 case 's':return soloAct(k,v.split(':')[2])
 case 'go':await go(i);break
 case 'nav':$('shell').classList.toggle('open');break
 case 'min':case 'max':wire(cmd);break
 case 'closeApp':wire('close');break
 case 'close':dlg.close();break

 case 'refreshV':B=await send('voices');ab=[];paint();break
 case 'detail':return assetInfo(i)
 case 'portrait':selectedVoice=i;$('pic').click();break
 case 'original':B=await send('portrait',{id:B[i].id,reset:true});dlg.close();paint(false);break
 case 'listen':await listen(i,t);break
 case 'ab':abOn=!abOn;ab=[];paint();break
 case 'pair':ab=ab.includes(i)?ab.filter(j=>j!==i):[...ab.slice(-1),i];paint(false);break
 case 'play':if(src?.live)return liveCommand(src.playing?{pause:true}:{play:true});if(!a.paused)a.pause();else if(src)await play();else if(view===7)notice('请先选择原声或适配样音');else if(P){if(!L.length)await readChapter();if(!done)return notice('请先制作这一章');await cue(idx,true,false)}break
 case 'mute':a.muted=!a.muted;liveCommand({gain:a.muted?0:volume});document.querySelector('[data-act="mute"]').innerHTML=ico(a.muted?'speaker-slash':'speaker-high');$('vol').textContent=a.muted?'静音':$('volume').value+'%';break
 case 'prev':case 'next':if(src?.live)return liveCommand({at:src.t+(cmd==='prev'?-10:10)});if(src?.kind==='single'){a.currentTime=Math.max(0,a.currentTime+(cmd==='prev'?-10:10));break}if(P||src)await step(cmd==='prev'?-1:1);break
 case 'pick':case 'solo':await cue(i,cmd==='solo',cmd==='solo');break
 case 'chapter':case 'hear':await openChapter(i,null,cmd==='hear');break
 case 'book':if(inTask())return notice('请等待当前项目完成');await project(projects[i]);await openChapter(1);break
 case 'import':$('file').click();break
 case 'create':{if(inTask())throw Error('请先等待当前制作完成');let list=await send('new',{title:$('projectName').value,text:window.novel});let name=list.find(x=>!projects.includes(x));projects=list;window.novel='';await project(name);await openChapter(1);break}
 case 'refresh':unload();await project(P.name);await readChapter();paint(false);break
 case 'folder':case 'result':await rpc('folder',{result:cmd==='result'});break
 case 'role':a.pause();role();break
 case 'newRole':modal('添加角色',field('角色名','<input id="newName" maxlength="40">'),'添加','addRole');break
 case 'addRole':await edit({new:$('newName').value});break
 case 'assign':return confirm45(P.roles[+$('role').value].id,$('mood').value)
 case 'binding':case 'bind':a.pause();binding(cmd==='bind'?i:P.roles.findIndex(r=>r.id===L[idx]?.role));break
 case 'saveVoice':{let vv=B[+$('voice').value];if(!vv)throw Error('未选择音色');await edit({role:P.roles[i].id,voice:vv.id,lang:langs[+$('lang').value],speed:speedValue('speed'),roleFX:+$('policy45').value?readFX():null});break}
 case 'inspect':ins=!ins;paint(false);break
 case 'search':{let el=$('find');el.parentElement.hidden=!el.parentElement.hidden;if(!el.parentElement.hidden)el.focus();else{search='';el.value='';rows()}break}
 case 'filter':filter=i;paint();break
 case 'mark':case 'unmark':{let l=L[i],m=cmd==='unmark'?P.marks[i]:P.marks.find(x=>l.ids.includes(x.id))||{id:l.id,text:l.text};P.marks=await rpc('mark',m);paint(false);break}
 case 'locate':{let m=P.marks[i];await openChapter(m.chapter,m.id);break}
 case 'problem':S.mode=false;await go(0);await cue(i);break
 case 'make':case 'single':make(i||0);break
 case 'runOne':case 'run':await make45(cmd==='runOne');break
 case 'retake':if(done&&L[idx]){a.pause();modal('局部重读',`<p>${esc(C[chapter-1].title)}</p><div class="clip">${esc(L[idx].text)}</div><p>仅合成当前语音组。先试听候选，采用后再更新该章及关联字幕和分集。</p>`,'生成候选','retry')}break
 case 'retry':await start('retake',{index:idx,ids:L[idx].ids});break
 case 'candidate':await changeSound('candidate',{},{kind:'candidate',name:C[job.chapter-1].title,label:'重读候选'});break
 case 'before':await openChapter(job.chapter);await cue(job.index);await go(3);break
 case 'replace':modal('采用重读候选','将保存为该章的新版本，保留上次版本。','采用','doReplace');break
 case 'doReplace':await start('replace');break
 case 'revert':modal('恢复原版本','恢复到该章上次重读前的版本。','恢复','doRevert');break
 case 'doRevert':await start('revert');break
 case 'stop':await send('stop');notice('已通知当前任务停止');break
 case 'preview':{let plan=await rpc('preview',opts());modal(`分集预览 · 共 ${plan.length} 集`,plan.map(([title,duration,mark])=>item(info(esc(title),esc(mark)),tm(duration))).join(''));break}
 case 'export':if(!outputs.some(Boolean))return notice('请选择导出项目');modal('确认缓存导出',`<p>${esc(P.name)}</p><p>${exportNames.filter((_,i)=>outputs[i]).join('、')}</p><p class="quiet">仅使用已有缓存，整书 M4B 会单独封装。</p>`,'开始导出','doExport');break
 case 'doExport':await start('export');break
 case 'subs':modal('仅补导字幕',`校验 ${interval} ${grouping?'章':'分钟'}分集文件，再补导同名 SRT 和 LRC。`,'开始补导','doSubs');break
 case 'doSubs':await start('subs');break
 }
}
document.onclick=e=>{
 let target=e.target.closest('[data-act]')||e.target.closest('.item')?.querySelector('button[data-act^="chapter:"]')
 if($('shell').classList.contains('open')&&!e.target.closest('#nav')){$('shell').classList.remove('open');return}
 if(target)act(target.dataset.act)
}
document.oninput=({target:t})=>{
 if(t.id==='vsearch'){voiceSearch=t.value;refreshVoices()}
 if(t.id==='find'){search=t.value;rows()}
 soloInput(t)
 if(t.id==='volume'){a.volume=volume=+t.value/100;liveCommand({gain:volume});if(a.muted)act('mute');$('vol').textContent=t.value+'%'}
}
document.onchange=async({target:t})=>{
 let i=+t.value
 if(t.id==='work'){work=i?t.selectedOptions[0].textContent:'';refreshVoices()}
 if(t.id==='abLang'){abLang=t.selectedOptions[0].textContent;ab=[];paint(false)}
 soloChange(t)
 if(t.id==='tempo'){a.playbackRate=tempo=[.8,.9,1,1.1,1.2,1.5,2][i];liveCommand({speed:tempo})}
 if(t.id==='size'){localsize=14+i*2;document.documentElement.style.setProperty('--size',localsize+'px')}
 if(t.id==='follow')follow=t.checked
 if(t.id==='interval')interval=t.value=Math.max(1,Math.min(600,Math.round(i)))
 if(/^out\d$/.test(t.id))outputs[+t.id[3]]=t.checked
 if(t.id==='grouping'){grouping=!!i;interval=i?3:30;paint(false)}
 if(t.id==='file'&&t.files.length){
 let file=t.files[0];t.value='';let buf=await file.arrayBuffer()
 try{window.novel=new TextDecoder('utf-8',{fatal:true}).decode(buf)}catch{window.novel=new TextDecoder('gb18030').decode(buf)}
 modal('导入小说',field('项目名称',`<input id="projectName" maxlength="80" value="${esc(file.name.replace(/\.txt$/i,'').slice(0,80))}">`)+`<p class="clip">${esc(window.novel.slice(0,100))}</p><p>本地分章和初步识别角色。同名自动编号。</p>`,'创建项目','create')
 }
 if(t.id==='pic'&&t.files.length){
 let f=t.files[0];t.value='';let img=await createImageBitmap(f),canvas=document.createElement('canvas')
 canvas.width=canvas.height=320;let s=Math.min(img.width,img.height)
 canvas.getContext('2d').drawImage(img,(img.width-s)/2,(img.height-s)/2,s,s,0,0,320,320);img.close()
 B=await send('portrait',{id:B[selectedVoice].id,data:canvas.toDataURL().split(',')[1]});dlg.close();paint(false)
 }
}
document.onkeydown=e=>{
 if(dlg.open||e.target.closest('input,textarea,select'))return
 if(e.altKey&&/^[1-9]$/.test(e.key)){e.preventDefault();go(+e.key-1);return}
 if(e.ctrlKey&&e.key==='f'){e.preventDefault();if(view===7)$('vsearch').focus();else if(view===0&&!S.mode)act('search');return}
 if(e.key==='Enter'&&e.target.matches('.cue'))e.target.click()
 if(e.key===' '&&!e.target.matches('button:focus-visible')){e.preventDefault();act('play')}
 if(view===0&&!S.mode&&L.length){if(e.key==='F8')act('retake');if(e.key.toLowerCase()==='m')act('mark:'+idx)}
}
for(let code=10;code<=17;code++)document.body.insertAdjacentHTML('beforeend',`<i class="resize e${code}" data-hit="${code}"></i>`)
let last=0
document.onmousedown=e=>{
 if(e.button!==0)return
 let hit=e.target.dataset.hit
 if(hit){wire('hit'+hit);return}
 if(!e.target.closest('.drag,#top')||e.target.closest('button,input,select'))return
 e.preventDefault()
 if(Date.now()-last<360){wire('max');last=0}else{last=Date.now();wire('hit2')}
}
async function init(){
 advancedInit();assetsInit();transport();document.body.insertAdjacentHTML('beforeend','<input hidden id="soloTXT" type="file" accept=".txt,text/plain">')
 host.addEventListener('message',e=>{if(e.data?.soloDir&&$('sBase')&&!S.doc.path){S.doc.base=e.data.soloDir;$('sBase').value=S.doc.base}})
 $('main').innerHTML=empty('正在读取共享声纹库…')
 let data=await send('init');B=data.bank;projects=data.names;langs=data.langs;await bootSingle()
 try{await project(data.selected)}catch(e){notice(e.message)}
 S.mode=!P;await go(B.length?0:7)
 const first=B.find(v=>v.id===S.doc.voice&&v.src.includes('原声'))
 if(S.mode&&first)await changeSound('voice',{id:first.id,type:'原声'},{kind:'voice',id:first.id,type:'原声',name:first.name,label:first.lang+'原声'},false)
 window.loaded=true
}
init()





