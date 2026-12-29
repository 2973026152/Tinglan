let subset=0,reference=null,recording=null,recordTimer
const asset=(cmd,d={})=>send('asset.'+cmd,d)
const ac=(key,text,icon='',cls='outline',disabled=false)=>btn('asset:'+key,text,icon,cls,'',disabled?'disabled':'')
function assetTabs(){
 return `<div class="seg">${['全部','收藏','已归档'].map((t,i)=>ac('filter:'+i,t,'',i===subset?'on':'')).join('')}</div>`
}
function assetsInit(){
 host.addEventListener('message',e=>{
 if(e.data?.referenceFile&&$('refPath')){
 $('refPath').value=e.data.referenceFile;invalidateRef()
 }
 })
 dlg.addEventListener('close',()=>{if(recording)recording.stop();if(src?.kind==='reference')a.pause();dlg.classList.remove('wideEditor')})
}
function invalidateRef(){
 reference=null
 if($('refStatus'))$('refStatus').textContent='请选择录音并试听，确认选段与逐字稿一致。'
}
function cloneWindow(){
 if(inTask())return go(3)
 invalidateRef()
 modal('克隆新音色',`<div class="refPanel">
 <div class="row"><input class="grow" placeholder="选择 WAV、MP3、FLAC、M4A 等音频" id="refPath" readonly>${ac('file','选文件…','folder-open')}${ac('mic','录音','microphone')}</div>
 <div class="row cuts">${field('起点（秒）','<input type="number" id="refAt" step=".1" min="0" value="0">')}${field('最多截取（秒）','<input type="number" id="refLen" min="2" max="30" value="30">')}${ac('preview','试听选段','play!')}</div>
 <p class="quiet small" id="refStatus">建议 5–12 秒清晰单人干声，实际选段需在 2–30 秒内。</p></div>
 <div class="refFields">${field('作品 / 分组','<input id="refGame" value="我的音色" maxlength="60">')}${field('角色名','<input id="refName" maxlength="60" placeholder="输入音色名">')}${field('原语言',sel('refLang',langs,0,'原语言'))}</div>
 ${field('原语言逐字稿','<textarea id="refText" placeholder="填写选段中实际说出的话，保留原语言。不要填翻译、人物介绍或情绪指令。" maxlength="1200"></textarea>')}
 <label class="row"><input id="refSynthetic" type="checkbox">这段参考是合成音频</label>
 <p class="quiet small">仅使用有权使用的录音。保存完整 ICL 和 24 kHz 参考副本，不修改原文件。</p>`,'提取并入库','asset:clone')
 dlg.classList.add('wideEditor')
 for(const id of ['refAt','refLen'])$(id).oninput=invalidateRef
}
async function previewRef(data={}){
 invalidateRef()
 const opts={path:$('refPath').value,start:+$('refAt').value,seconds:+$('refLen').value,...data}
 const sound=await asset('prepare',opts)
 if(!$('refStatus'))return
 reference={token:sound.file,start:opts.start,seconds:opts.seconds,path:opts.path}
 $('refStatus').textContent=`已选 ${sound.duration.toFixed(2)} 秒 · ${sound.source}`
 unload();src={...sound,kind:'reference',name:'参考选段',label:'24 kHz'}
 a.src='https://audio.tinglan.test/'+sound.file;a.currentTime=0;a.playbackRate=1;draw();sync();await play()
}
async function mic(){
 if(recording){recording.stop();return}
 a.pause();if(src?.live)unload()
 const stream=await navigator.mediaDevices.getUserMedia({audio:true})
 if(!$('refStatus')){stream.getTracks().forEach(t=>t.stop());return}
 const chunks=[],rec=new MediaRecorder(stream,{mimeType:'audio/webm'}),button=dlg.querySelector('[data-act="asset:mic"]')
 recording=rec
 rec.ondataavailable=e=>chunks.push(e.data)
 rec.onstop=async()=>{
 stream.getTracks().forEach(t=>t.stop());clearTimeout(recordTimer);recording=null
 if(!button.isConnected||!dlg.open)return
 button.textContent='录音'
 $('refPath').value='麦克风.webm';$('refAt').value=0;$('refLen').value=30
 const reader=new FileReader()
 reader.onload=()=>{if(button.isConnected&&dlg.open){button.dataset.record=reader.result.split(',')[1];previewRef({record:button.dataset.record}).catch(x=>$('refStatus').textContent=x.message)}}
 reader.readAsDataURL(new Blob(chunks))
 }
 rec.start();invalidateRef();button.textContent='结束录音';$('refStatus').textContent='录音中，最长 30 秒。'
 recordTimer=setTimeout(()=>{if(rec.state==='recording')rec.stop()},30000)
}
async function assetStart(args){
 if(inTask()||waiting)return
 waiting=true;wire('busy');unload()
 try{job=await asset('start',args);dlg.close();await go(3);setTimeout(poll,500)}
 catch(e){wire('idle');throw e}finally{waiting=false}
}
function assetQueue(){
 return page('制作队列','音色库 · 独占使用现有 Q8 模型',ac('return','返回音色库','arrow-left'))+card(`<div class="pad"><h2>${esc(job.name)}</h2><div class="progress"><div id="meter" style="width:${job.i*100}%"></div></div><p id="msg">${esc(job.msg)}</p>${job.state==='ok'?ac('return','查看音色','vinyl-record','primary'):job.state==='busy'&&job.action==='adapt'?btn('stop','停止','','outline'):''}</div>`)
}
async function assetDone(){
 B=await send('voices');ab=[];paint(false)
 if(job.state==='ok'){notice('音色库已更新');if(view===3)await assetAction('return')}
 else notice(job.msg)
}
async function assetInfo(i){
 let v=B[i],data=await asset('info',{id:v.id})
 modal('管理音色',`<div class="row">${face(v,61)}${info(esc(v.name),esc(v.game)+' · '+esc(v.lang))}${ac('star:'+i,v.favorite?'取消收藏':'收藏',v.favorite?'bookmark-simple!':'bookmark-simple')}</div>
 <p class="small quiet">固定绑定名　${esc(v.id)}<br>${data.codes&&data.tokens?'完整 ICL':'仅向量'} · ${data.dimensions} 维 · ${data.tokens} 个参考词元${data.source?'<br>来源　'+esc(data.source):''}</p>
 <div class="clip transcript">${esc(data.text||'未保存逐字稿')}</div>
 <div class="row sbuttons">${v.src.map(t=>ac('hear:'+i+':'+t,t==='原声'?v.lang+'原声':t==='合成参考'?t:t+'适配','play!')).join('')}</div>
 <div class="row">${sel('targetLang',langs,langs.findIndex(l=>l!==v.lang&&!v.src.includes(l)),'目标语')}${ac('adapt:'+i,'生成适配样音','waveform','outline',inTask())}</div>
 <div class="gap"></div><div class="row sbuttons">${ac('edit:'+i,'编辑显示信息','pencil-simple')}${btn('portrait:'+i,'换头像…','image','outline')}${v.custom?btn('original:'+i,'还原头像'):''}${ac('folder:'+i,'打开目录','folder-open')}${ac('archive:'+i,v.archived?'恢复显示':'归档','tray')}</div>
 <p class="quiet small">显示名与分类只影响音色库。归档保留文件和历史任务绑定。</p>`,v.archived?'关闭':'用于单角色',v.archived?'close':'asset:use:'+i)
}
async function assetAction(k,t,u){
 let i=+t,v=B[i]
 switch(k){
 case 'new':return cloneWindow()
 case 'file':if(!recording){delete dlg.querySelector('[data-act="asset:mic"]').dataset.record;wire('referenceFile')}return
 case 'preview':if(!recording)return previewRef({record:dlg.querySelector('[data-act="asset:mic"]').dataset.record});return
 case 'mic':return mic()
 case 'clone':
 if(recording||!reference||reference.path!==$('refPath').value)throw Error('请先试听选段')
 if(!$('refName').value.trim()||!$('refGame').value.trim()||!$('refText').value.trim())throw Error('请填写分组、角色名和原语言逐字稿')
 return assetStart({action:'clone',token:reference.token,name:$('refName').value,game:$('refGame').value,lang:langs[+$('refLang').value],text:$('refText').value,synthetic:$('refSynthetic').checked})
 case 'return':subset=0;voiceSearch=job.voice||'';work='';abOn=false;await go(7);return
 case 'filter':subset=i;voiceSearch='';work='';paint();return
 case 'hear':return listen(i,u)
 case 'adapt':return assetStart({action:'adapt',id:v.id,lang:langs[+$('targetLang').value]})
 case 'folder':return asset('folder',{id:v.id})
 case 'edit':return modal('编辑显示信息',field('显示名',`<input id="assetName" value="${esc(v.name)}" maxlength="60">`)+field('作品 / 分组',`<input id="assetGame" value="${esc(v.game)}" maxlength="60">`)+`<small>原绑定名「${esc(v.id)}」保持不变。</small>`,'保存','asset:save:'+i)
 case 'save':case 'star':case 'archive':{
 const patch=k==='save'?{name:$('assetName').value,game:$('assetGame').value}:k==='star'?{favorite:!v.favorite}:{archived:!v.archived}
 B=await asset('manage',{id:v.id,...patch});work='';voiceSearch='';dlg.close();paint(false);return}
 case 'use':if(soloBusy())throw Error('请等待当前任务完成')
 if(S.doc.path)S.doc={...draft(S.doc.text,S.doc.name),base:S.doc.base,lang:S.doc.lang,step:S.doc.step}
 S.doc.voice=v.id;S.doc.choice=v.lang===S.doc.lang?'icl':'adapt';S.index=0;S.mode=true;return go(0)
 }
}

