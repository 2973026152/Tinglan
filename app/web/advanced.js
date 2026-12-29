const advButton=(k,label,icon='')=>btn('adv:'+k,label,icon,'outline')
let pendingChange
function advancedMenu(k){
 if(inTask()||waiting)return go(3)
 if(k==='append')return modal('追加章节',`<p>将 TXT 追加至《${esc(P.name)}》末尾，保留旧章与语音缓存。追加前自动保存快照。</p>${P.canRestore?advButton('back','恢复追加前的工程'):''}`,'选择 TXT…','adv:txt')
 if(k==='back')return modal('恢复追加前的工程','<p>本次追加及之后的角色和标签编辑将从当前项目撤回。保留历史快照和音频文件。</p>','确认恢复','adv:restore')
 if(k==='tags')return modal('通用标注','<p>导出原文单元和标签模板，按模板填写已有角色 ID、情绪及待确认状态。导入 JSON 数组时先核验标签，锁定的单元维持原样。</p>'+advButton('template','导出模板和原文','export'),'选择 JSON…','adv:json')
 if(k==='template')return rpc('advanced',{action:k}).then(()=>notice('已生成标注输入和标签模板'))
 if(k==='align')return modal('离线精对齐','<p>选择本项目内已有同名 SRT 的 WAV 或 MP3。CPU 逐段校验，通过的时间另存为候选字幕，原文件保持不变。开始后请等待当前文件处理完成。</p>'+btn('folder','打开项目目录','folder-open','outline'),'选择音频…','adv:audio')
 if(['txt','json','audio'].includes(k)){wire('pick-'+k);return}
 if(k==='restore'||k==='commit')return applyChange(k)
}
async function previewChange(kind,path){
 const action={txt:'append',json:'tags',audio:'align'}[kind]
 const d={action,path,...route()}
 if(action==='align'){
  pendingChange=d
  return modal('开始离线精对齐',`<p>${esc(path)}</p>保留原字幕，另存通过检查的候选。`,'开始','adv:commit')
 }
 const result=await send('advanced',d)
 pendingChange={...d,digest:result.digest,apply:true}
 modal(action==='append'?'确认追加':'确认导入标签',`<p>${esc(path)}</p><p>${esc(result.summary)}</p>`,'确认写入','adv:commit')
}
async function applyChange(k){
 if(inTask()||waiting)return
 const d=k==='restore'?{...route(),action:'restore'}:pendingChange
 if(d.name!==P.name||d.rev!==P.rev)throw Error('项目已更改，请重新选择')
 if(d.action==='align')return start('align',{path:d.path})
 waiting=true
 try{
 const message=await send('advanced',d)
 dlg.close();unload();job=null;L=[];idx=0
 await project(d.name);await readChapter();await go(d.action==='tags'?2:1);notice(message)
 }finally{waiting=false}
}
function advancedInit(){
 host.addEventListener('message',e=>{if(e.data?.picked)previewChange(e.data.picked,e.data.path).catch(displayErr)})
}
