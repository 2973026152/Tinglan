// 单角色只持有视图状态。当前草稿、任务快照、A/B 待应用设置彼此独立。
const single=(cmd,d={})=>send('solo.'+cmd,d)
const S={mode:false,live:true,index:0,cfg:null,doc:null,trial:null,ab:null,voice:null,line:'清晨的风从窗边吹过，树叶轻轻地晃动。她合上那本书，笑着说，今天也去河边走走吧。'}
const clone=v=>structuredClone(v)
function draft(text='',name='配音'){
 return {text,name,base:S.cfg.history.base,voice:B[0]?.id,lang:'中文',choice:'auto',step:20,parts:[]}
}
async function bootSingle(){
 S.cfg=await single('config');S.doc=draft();S.voice=clone(S.doc)
 S.pick=S.cfg.name;S.opts=clone(S.cfg.options)
}
const enable=ok=>ok?'':'disabled'
const sb=(cmd,t,icon='',cls='outline',ok=true)=>btn('s:'+cmd,t,icon,cls,'',enable(ok))
const soloBusy=()=>inTask()||waiting
function modeBar(){
 return `<div class="modebar"><div class="seg">${sb('multi','多角色小说','',S.mode?'':'on')}${sb('solo','单角色长文本','',S.mode?'on':'')}</div><span class="grow"></span>${S.mode?sb('new','新建','plus','',!soloBusy())+sb('txt','导入 TXT…','file-text','',!soloBusy())+sb('open','打开任务…','folder-open','outline',!soloBusy()):''}</div>`
}
function settingsLine(o){
 return S.cfg.fields.map(([k,t])=>t+' '+o.sampling[k]).join(' · ')+'　'+(Object.keys(o.effects).filter(k=>o.effects[k]).map(k=>S.cfg.fx[k]).join(' / ')||'无后期')
}
function chooseVoice(d,prefix){
 return `<div class="voice row">${face(byVoice(d.voice),46)}${info(esc(byVoice(d.voice)?.name||d.voice||'请先克隆音色'),esc(byVoice(d.voice)?.game||''))}${byVoice(d.voice)?.src.includes('原声')?ib('listen:'+B.indexOf(byVoice(d.voice))+':原声','play!','听原声'):''}</div>
 ${field('音色',sel(prefix+'voice',B.map(x=>x.id),B.findIndex(x=>x.id===d.voice),'音色'))}
 <div class="soloPair">${field('朗读语言',sel(prefix+'lang',langs,langs.indexOf(d.lang),'朗读语言'))}${field('克隆模式',sel(prefix+'choice',Object.keys(S.cfg.modes),Object.values(S.cfg.modes).indexOf(d.choice),'克隆模式'))}</div>`
}
function soloEditor(){
 const d=S.doc,locked=!!d.path,p=d.parts[S.index],complete=locked&&d.parts.every(x=>x.ready),allow=!soloBusy()
 $('main').innerHTML=`<section id="center" class="solo">${modeBar()}<div class="soloTitle row">${locked?`<h2 class="cut">${esc(d.name)}</h2>${tag('任务快照')}`:`<input id="sName" value="${esc(d.name)}" placeholder="任务名称" maxlength="80" aria-label="任务名称">`}<span class="grow"></span><span id="sCount" class="quiet small">${d.text.length.toLocaleString()} 字</span>${locked?sb('copy','复制为新任务','copy','outline',allow):sb('plan','预览分段','list','outline')}</div>
 <textarea id="sBody" class="scroll" placeholder="粘贴长文本，或导入 TXT。按句子与自然段自动分段。" ${locked?'readonly':''}>${esc(d.text)}</textarea>
 <div class="spread soloTitle"><b>分段清单　<span class="quiet small">${d.parts.length} 段${d.parts.length?'　·　'+tm(d.parts.reduce((a,v)=>a+v.seconds,0)):''}</span></b>
 <div class="row">${p?.ready?sb('part','试听','play!','accent')+sb('local','局部重读','arrows-clockwise','outline',allow):''}</div></div>
 <div class="scroll partList">${d.parts.map((v,i)=>`<button class="wide row ${i===S.index?'selected':''}" data-act="s:pick:${i}"><b>${pad(i+1)}</b><span class="grow cut">${esc(d.text.slice(v.a,v.z).trim().slice(0,70))}</span><span class="time">${v.ready?'':'≈'}${tm(v.seconds)}</span>${tag(v.ready?'已完成':'待生成',v.ready?'ok':'')}</button>`).join('')||'<small>预览分段后可点击定位原文</small>'}</div>
 <div class="sFooter row"><label class="row"><input type="checkbox" id="sLive" ${S.live?'checked':''}>边生成边听</label><span class="grow"></span>${complete?sb('original','原速试听','play!','',d.merged)+sb('export','导出 WAV','export','primary',allow):sb('run',locked?'开始 / 续跑':'开始制作','play!','primary',allow)}</div></section>
 <aside id="inspector" class="scroll soloPanel"><h2>${locked?'任务设置':'单角色设置'}</h2><fieldset ${locked?'disabled':''}>${chooseVoice(d,'s_')}
 ${field('语速 · 保音高',sel('sStep',Array.from({length:9},(_,i)=>((i+16)/20).toFixed(2)+' ×'),d.step-16,'语速'))}</fieldset>
 <div class="spread"><b>${esc((locked?d.preset:S.cfg.name)||'自定义')}</b>${sb('tune','声音微调','sliders-horizontal','accent')}</div>
 <p class="small quiet">${settingsLine(locked?d.options:S.cfg.options)}</p>
 ${locked?'<p class="small quiet">续跑保留任务参数。更换声音设置请复制为新任务。</p>':''}
 ${field('输出目录',`<input id="sBase" title="${esc(d.path||d.base)}" value="${esc(d.path||d.base)}" ${locked?'readonly':''}>`)}
 ${locked?sb('folder','打开作品目录','folder','wide outline'):sb('browse','选择目录…','folder','wide outline')}
 ${S.trial===d.path&&locked?card(item(sb('A','听原句'),sb('B','听候选'))+sb('accept','采用候选','check','primary wide',allow)):''}</aside>`
 if(p)document.querySelector('.partList .selected')?.scrollIntoView({block:'nearest'})
}
function singlePage(){
 let d=S.doc,completed=d.parts.filter(p=>p.ready).length
 $('top').querySelector('.title').textContent=d.name+' · 单角色长文本'
 $('top').querySelector('[data-act="go:5"]').outerHTML=sb('tune','声音微调','sliders-horizontal')
 $('top').querySelector('[data-act="make"]').outerHTML=inTask()?btn('go:3','查看队列','stack','primary'):d.path&&completed===d.parts.length?sb('export','导出 WAV','export','primary'):sb('run',d.path?'开始 / 续跑':'开始制作','play!','primary')
 $('nav').querySelector('.machine').innerHTML=`<div class="spread">单角色进度 <b>${completed} / ${d.parts.length} 段</b></div><div class="progress"><div style="width:${completed*100/(d.parts.length||1)}%"></div></div>Qwen3-TTS　·　24 kHz`
}
function singleQueue(){
 const busy=inTask(),ok=job.state==='ok'
 return page('制作队列',job.action==='ab'?'同句对比 · 共享单实例队列':'单角色长文本 · 共享单实例队列',sb('back','返回工作区','arrow-left'))+
 card(`<div class="pad"><div class="spread"><h2>${esc(job.name)}</h2>${tag(busy?'进行中':ok?'已完成':job.state==='stop'?'已停止':'失败',ok?'ok':'')}</div><div class="progress"><div id="meter" style="width:${job.i*100/job.total}%"></div></div><p id="msg">${esc(job.msg)}</p><div class="row sbuttons">
 ${busy?(job.action==='ab'?'短句 A/B 正在依次合成':sb('halt','停止并保留进度','stop!')):ok&&job.action==='ab'?abButtons():ok&&job.action==='trial'?sb('A','听原句','play!')+sb('B','听候选','play!')+sb('accept','采用候选…','check','primary'):ok&&job.file?sb('final','试听成品','play!','primary')+sb('folder','打开目录','folder'):sb('back','查看任务','arrow-right')}</div></div>`)
}
function abButtons(){
 return sb('a','A · 默认','play!')+sb('raw','B · 原速','play!')+sb('b','B · 成品','play!','primary')
}
function tuning(){
 const cfg=S.cfg,keys=Object.keys(cfg.presets),user=!!S.pick&&!cfg.builtin.includes(S.pick),fields=cfg.fields
 return page('声音微调','应用后用于新单角色任务，已存任务和多角色选角保持原设置。',sb('solo','返回单角色','arrow-left'))+
 `<div class="two tune"><div class="card pad"><div class="spread"><h2>采样与后期</h2>${sb('reset','恢复默认','','accent')}</div>
 <div class="row tuneSelect">${sel('preset',['自定义',...keys],keys.indexOf(S.pick)+1,'声音预设')}${sb('add','另存为…','plus')}</div>
 <div class="row">${sb('rename','重命名…','','quiet',user)}${sb('overwrite','覆盖…','','quiet',user)}${sb('delete','删除…','','quiet',user)}</div>
 ${fields.map(([k,t,low,hi,step])=>`<label class="knob"><span>${t}</span><input id="range_${k}" type="range" min="${low}" max="${hi}" step="${step}" value="${S.opts.sampling[k]}"><input id="num_${k}" type="number" min="${low}" max="${hi}" step="${step}" value="${S.opts.sampling[k]}"></label>`).join('')}
 <h3>CPU 后期</h3><div class="row sbuttons">${Object.entries(cfg.fx).map(([k,t])=>`<label class="row"><input id="fx_${k}" type="checkbox" ${S.opts.effects[k]?'checked':''}>${t}</label>`).join('')}</div>
 <p class="small quiet">原始 WAV 保留。监听使用处理前的音频。</p><div class="gap"></div>${sb('apply','应用并保存','check','wide primary')}<p class="small quiet">当前已应用　${esc(cfg.name||'自定义')}</p></div>
 <div class="card pad soloPanel"><h2>同句试听</h2>${chooseVoice(S.voice,'ab_')}<textarea id="abLine" maxlength="300" aria-label="试听短句">${esc(S.line)}</textarea>
 <p class="quiet small">A 使用默认采样，B 使用左侧参数。仅后期不同时，B 复用 A 原声。</p>
 ${sb('ab','生成同句 A/B','headphones','primary wide',!soloBusy())}
 ${S.ab?`<p>上次试听 · ${esc(S.ab.voice)}</p><p class="small quiet">${esc(S.ab.text)}</p><div class="row sbuttons">${abButtons()}</div>`:''}</div></div>`
}
function readOptions(){
 const sampling={},effects={}
 for(const [k,t,min,max] of S.cfg.fields){
 let el=$('num_'+k),v=el.valueAsNumber
 if(!Number.isFinite(v)||v<min||v>max||k==='top_k'&&!Number.isInteger(v))throw Error(t+' 超出范围，请填写 '+min+' 至 '+max)
 sampling[k]=v
 }
 for(const k in S.cfg.fx)effects[k]=$('fx_'+k).checked
 return S.opts={sampling,effects}
}
function presetSelect(name){
 S.pick=name;if(name)S.opts=clone(S.cfg.presets[name]);paint(false)
}
async function manage(op){
 const old=S.pick,previous=S.cfg.presets[old],name=$('presetName')?.value.trim()||''
 if(op==='apply')readOptions()
 S.cfg=await single('preset',{op,old,previous,new:name,...S.opts})
 if(dlg.open)dlg.close()
 if(op==='delete')S.pick=''
 else if(op==='rename'||op==='add')S.pick=name
 else if(op==='apply'){S.pick=S.cfg.name;S.opts=clone(S.cfg.options)}
 paint(false);notice(op==='apply'?'已保存，重启后自动恢复':'预设已更新')
}
async function openSingle(path){
 if(job?.single&&!inTask()&&job.action!=='ab'&&job.path!==path)job=null
 S.doc=await single('open',{path});S.cfg.history={base:S.doc.base,path};S.index=0;S.mode=true;S.trial=null
 await go(0)
}
async function singleStart(action){
 if(soloBusy())return
 if(dlg.open)dlg.close()
 let d=S.doc,args
 waiting=true
 try{
 if(action==='ab'){
 args={...S.voice,...readOptions(),text:S.line,title:'同句 A/B · '+S.voice.voice}
 }else{
 if(!d.path){
 if(action!=='run')throw Error('请先打开任务')
 d=S.doc=await single('create',{...d,...S.cfg.options,title:d.name})
 }
 args={path:d.path,revision:d.revision,title:d.name,index:S.index,point:S.point,live:S.live,gain:a.muted?0:volume,speed:tempo}
 }
 unload();wire('busy')
 job=await single('start',{action,...args})
 if(args.live&&['run','redo','trial'].includes(action))beginLive(d.voice)
 await go(3);setTimeout(poll,400)
 }catch(e){wire('idle');throw e}
 finally{waiting=false}
}
async function singleDone(){
 if(src?.live&&!src.duration&&job.state!=='ok')unload()
 if(job.action==='ab'){
 if(job.state==='ok')S.ab=job
 }else{
 S.doc=await single('open',{path:S.doc.path});S.cfg.history={base:S.doc.base,path:S.doc.path}
 if(job.state==='ok')S.trial=job.action==='trial'?S.doc.path:null
 }
 paint(false);notice(job.msg)
}
function beginLive(name){
 src={live:true,kind:'live',name,label:'实时监听',file:'live',duration:0,wave:[],t:0,playing:true}
 const owner=src
 async function tick(){
 if(src!==owner)return
 const p=await single('live')
 if(src!==owner)return
 if(!p){if(inTask())setTimeout(tick,120);else unload();return}
 Object.assign(owner,p);sync();draw()
 document.querySelector('.play').innerHTML=ico(p.playing?'pause!':'play!',20)
 if(p.error){notice(p.error);unload();return}
 if(!p.ended)setTimeout(tick,210)
 }
 tick()
}
function liveCommand(d){
 if(src?.kind==='live'){
 if(src.ended&&d.play){const name=src.name;single("live",d).then(()=>beginLive(name));return}
 return single('live',d)
 }
}
async function singlePlay(kind){
 const sample=['a','b','raw'].includes(kind)
 const label={a:'A · 默认',raw:'B · 原速',b:'B · 成品',part:'第 '+(S.index+1)+' 段',A:'原句',B:'候选',original:'原速 WAV',final:'导出成品'}[kind]
 await changeSound('solo.sound',{kind,path:S.doc.path,index:S.index},{kind:'single',name:sample?S.ab.voice:S.doc.voice,label})
}
function soloInput(t){
 const id=t.id
 if(id==='sBody'){
 S.doc.text=t.value;S.doc.parts=[];S.index=0;document.querySelector('.partList').previousElementSibling.querySelector('b').textContent='分段清单';$('sCount').textContent=t.value.length+' 字'
 document.querySelector('.partList').innerHTML='<small>原文已改，请重新预览分段</small>'
 }
 if(id==='abLine')S.line=t.value
 if(id==='sName'){S.doc.name=t.value;$('top').querySelector('.title').textContent=t.value+' · 单角色长文本'}
 if(id==='sBase')S.doc.base=t.value
 if(/^(num|range)_/.test(id)){
 const [kind,...rest]=id.split('_'),k=rest.join('_')
 if(t.value!==''){$((kind==='num'?'range_':'num_')+k).value=t.value;S.opts.sampling[k]=+t.value}
 }
 if(id.startsWith('fx_'))S.opts.effects[id.slice(3)]=t.checked
}
async function soloChange(t){
 const id=t.id,i=+t.value
 if(id==='preset')presetSelect(i?Object.keys(S.cfg.presets)[i-1]:'')
 if(id==='sLive')S.live=t.checked
 if(id==='sStep')S.doc.step=16+i
 if(id==='soloTXT'&&t.files.length){
 const f=t.files[0];t.value=''
 const buf=await f.arrayBuffer();let text
 try{text=new TextDecoder('utf-8',{fatal:true}).decode(buf)}catch{text=new TextDecoder('gb18030').decode(buf)}
 if(job?.single&&!inTask()&&job.action!=='ab')job=null
 S.doc=draft(text,f.name.replace(/\.txt$/i,'').slice(0,80));S.index=0;paint()
 }
 if(/^(s|ab)_(voice|choice|lang)$/.test(id)){
 let key=id.split('_')[1],d=id.startsWith('ab')?S.voice:S.doc
 d[key]=key==='voice'?B[i].id:key==='choice'?Object.values(S.cfg.modes)[i]:langs[i]
 if(key==='lang'&&d===S.doc)d.parts=[]
 if(key!=='choice'){
 const raw=byVoice(d.voice)?.lang
 d.choice=raw===d.lang?'icl':raw&&raw!=='待核实'?'adapt':'auto'
 }
 paint(false)
 }
}
async function soloAct(k,v){
 let d=S.doc
 switch(k){
 case 'multi':S.mode=false;return go(0)
 case 'solo':S.mode=true;return go(0)
 case 'back':return job.action==='ab'?go(9):soloAct('solo')
 case 'tune':S.voice={voice:d.voice,lang:d.lang,choice:d.choice};return go(9)

 case 'browse':wire('soloDir');break
 case 'new':case 'copy':
 if(job?.single&&!inTask()&&job.action!=='ab')job=null
 S.doc=k==='new'?draft():{...draft(d.text,d.name),voice:d.voice,choice:d.choice,lang:d.lang,base:d.base,step:d.step}
 S.index=0;S.trial=null;paint();break
 case 'txt':$('soloTXT').click();break
 case 'open':{
 const list=await single('list',{base:d.base})
 modal('打开单角色任务',field('任务目录',`<input id="sPath" placeholder="填写作品文件夹完整路径" value="${esc(d.path||S.cfg.history.path||'')}">`)+`<div class="scroll taskList">${list.map((x,i)=>btn('s:load:'+i,esc(x.split('\\').pop()),'folder','navitem')).join('')}</div>`,'打开','s:load')
 S.list=list;break}
 case 'load':return openSingle(v===undefined?$('sPath').value:S.list[+v])
 case 'folder':return single('folder',{path:d.path})
 case 'plan':d.parts=await single('plan',{lang:d.lang,text:d.text});S.index=0;paint();break
 case 'pick':{
 S.index=+v;paint(false);const p=d.parts[S.index],txt=$('sBody')
 // Python 的原文偏移按码点计，浏览器选区按 UTF-16 计。
 const chars=Array.from(d.text),at=n=>chars.slice(0,n).join('').replace(/\r\n?/g,'\n').length
 txt.focus();txt.setSelectionRange(at(p.a),at(p.z))
 txt.scrollTop=txt.scrollHeight*p.a/chars.length;break}
 case 'local':{
 const p=d.parts[S.index],chars=Array.from(d.text)
 modal('局部重读',`<p>选一句生成候选，试听满意后再替换。也可直接重新生成整段。</p><div class="scroll taskList">${p.clips.map(([x,y],i)=>btn('s:clip:'+i,esc(chars.slice(x,y).join('')),'microphone','clipBtn')).join('')}</div>`,'重做整段…','s:redoAsk');break}
 case 'clip':S.point=d.parts[S.index].clips[+v][0];return singleStart('trial')
 case 'redoAsk':modal('重新生成整段？','使用当前任务的采样快照。生成成功后更新此段及完整 WAV。','重做整段','s:redo');break
 case 'accept':modal('采用候选？','使用已听过的候选 WAV 局部替换并重新拼接。','采用','s:confirm');break
 case 'confirm':return singleStart('accept')
 case 'halt':return send('stop')
 case 'run':case 'redo':case 'export':case 'ab':return singleStart(k)
 case 'a':case 'b':case 'raw':case 'part':case 'original':case 'final':case 'A':case 'B':return singlePlay(k)
 case 'apply':return manage('apply')
 case 'reset':return presetSelect(S.cfg.builtin[0])
 case 'add':case 'rename':case 'delete':case 'overwrite':{
 if(k!=='delete')readOptions()
 let title={add:'另存预设',rename:'重命名',delete:'删除预设',overwrite:'覆盖预设'}[k]
 modal(title,['add','rename'].includes(k)?field('预设名称',`<input id="presetName" maxlength="48" value="${esc(k==='rename'?S.pick:'')}">`):`<p>确认${title}「${esc(S.pick)}」？${k==='delete'?'保留当前参数。':'使用面板当前数值。'}</p>`,'确认','s:manage:'+k);break}
 case 'manage':return manage(v)
 }
}

