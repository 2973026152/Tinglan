let library45={meta:{},trash:[]},shelf='',shelfTab=0,castOrder=0,collapsed45=new Set(),next45=null
const fb=(key,title,icon='',cls='outline')=>btn('flow:'+key,title,icon,cls)
const usage=v=>P.roles.filter(r=>r.voice===v.id||r.styles?.includes(v.id))
const speedBox=(id,r)=>`<input type="number" class="speed45" id="${id}" value="${(r.speed/20).toFixed(2)}" min=".25" max="5" step=".05" aria-label="角色倍速"> ×`
function speedValue(id){
 const el=$(id);if(!el.value||!el.checkValidity())throw Error('倍速为 0.25–5，步长 0.05')
 return Math.round(+el.value*20)
}
function effects45(opts){
 return '<div class="row fx45">'+Object.entries(S.cfg.fx).map(([k,t])=>`<label><input type="checkbox" id="fx45${k}" ${opts[k]?'checked':''}> ${esc(t)}</label>`).join('')+'</div>'
}
const readFX=()=>Object.fromEntries(Object.keys(S.cfg.fx).map(k=>[k,$('fx45'+k).checked]))
function cast45(){
 const list=P.roles.map((r,i)=>({r,i,v:byVoice(r.voice)}))
 list.sort((a,b)=>[b.r.count-a.r.count,Number(!!a.v)-Number(!!b.v),(a.v?.game||'').localeCompare(b.v?.game||'','zh'),a.r.name.localeCompare(b.r.name,'zh')][castOrder])
 return page('角色选角',P.roles.length+' 个角色 · 已用 '+new Set(list.filter(x=>x.v).map(x=>x.v.id)).size+' 种音色 · '+list.filter(x=>!x.v).length+' 个未绑定', '<div class="row">'+advButton('tags','通用标注…')+btn('newRole','添加角色','plus','outline')+'</div>')+
 '<div class="spread controls45">'+sel('sort45',['台词数量','未绑定优先','音色作品','角色名称'],castOrder,'角色排序')+fb('fx','全书 CPU 后期','sliders-horizontal')+'</div>'+
 card(list.map(({r,i,v})=>item(face(v),info(esc(r.name),r.count+' 个单元 · '+(r.effects?'独立后期':'跟随全书')),btn('bind:'+i,esc(v?.name||'分配音色')+ico('caret-down',14),'','outline pick45'),tag(v?usage(v).length+' 人使用':'未绑定'),v?.src.length?ib('listen:'+B.indexOf(v)+':'+(v.src.includes(r.lang)?r.lang:v.src[0]),'play!','试听 '+(v.src.includes(r.lang)?r.lang+'适配':v.src[0])):'',`<span>${speedBox('rate45'+i,r)}</span>`,fb('rate:'+i,'应用'))).join(''))
}
function bind45(i){
 if(i<0)return role()
 const r=P.roles[i],games=[...new Set(B.map(v=>v.game))].sort((a,b)=>a.localeCompare(b,'zh'))
 modal('选角 · '+esc(r.name),`<p class="quiet">影响 ${r.chapters.length} 章 · ${r.count} 个单元</p><div class="row">${sel('group45',['全部作品','仅空闲',...games],0,'音色分类')}<input id="find45" placeholder="搜索音色或作品"></div>
 <div class="row controls45"><select id="voice" class="grow" aria-label="音色"></select><span id="try45"></span></div><div id="used45" class="quiet"></div>
 <div class="row controls45">${field('朗读语言',sel('lang',langs,langs.indexOf(r.lang),'朗读语言'))}${field('倍速',speedBox('speed',r))}</div>
 <div class="row">${sel('policy45',['跟随全书 CPU 后期','本角色单独设置'],Number(!!r.effects),'角色后期')}</div>${effects45(r.effects||P.effects)}`,'保存角色','saveVoice:'+i)
 const update=()=>{
 const v=B[+$('voice').value];$('used45').textContent=v?usage(v).map(x=>x.name).join('、')||'当前空闲':'没有匹配音色'
 $('try45').innerHTML=v?v.src.map(t=>btn('listen:'+B.indexOf(v)+':'+t,t==='原声'||t==='合成参考'?t:t+'适配','play!','accent')).join(''):''
 }
 const filter=()=>{
 let g=+$('group45').value,k=$('find45').value.trim().toLowerCase(),chosen=$('voice').value||String(B.findIndex(x=>x.id===r.voice))
 $('voice').innerHTML='<option value="-1">选择音色</option>'+B.map((v,n)=>({v,n})).filter(({v})=>(!v.archived||v.id===r.voice)&&(g===0||g===1&&!usage(v).length||v.game===games[g-2])&&(v.name+v.game+v.id).toLowerCase().includes(k)).sort((a,b)=>a.v.game.localeCompare(b.v.game,'zh')||a.v.name.localeCompare(b.v.name,'zh')).map(({v,n})=>`<option value="${n}" ${+chosen===n?'selected':''}>${esc(v.game+' · '+v.name)} · ${usage(v).length||'空闲'}</option>`).join('')
 update()
 }
 $('group45').onchange=$('find45').oninput=filter;$('voice').onchange=update;filter()
 const policy=()=>Object.keys(S.cfg.fx).forEach(k=>{let e=$('fx45'+k);e.disabled=!+$('policy45').value;if(e.disabled)e.checked=P.effects[k]})
 $('policy45').onchange=policy;policy()
}
async function libraryOp(op,d={}){
 library45=await send('library45',{op,...d});projects=library45.names
}
function shelves(){
 let groups=new Map()
 const rows=shelfTab===2?library45.trash:projects
 rows.forEach((name,i)=>{
 const m=library45.meta[name]||{},g=m.group||'未分组'
 if((shelfTab!==2&&Number(!!m.archived)!==shelfTab)||!(name+g).toLowerCase().includes(shelf.toLowerCase()))return
 if(!groups.has(g))groups.set(g,[])
 groups.get(g).push(item(ico('book-open',19),info(esc(name)),shelfTab===2?fb('restore:'+i,'恢复'):((P?.name===name?tag('当前'):'')+fb('group:'+i,'分组')+fb('archive:'+i,m.archived?'取消归档':'归档')+fb('remove:'+i,'移入回收站','','accent')+btn('book:'+i,'打开','arrow-right','outline'))))
 })
 return [...groups].map(([g,items])=>`<details class="shelf45" ${shelf||!collapsed45.has(g)?'open':''}><summary data-group="${esc(g)}">${esc(g)} · ${items.length}</summary>${card(items.join(''))}</details>`).join('')||empty('暂无匹配项目')
}
function books45(){
 return page('项目库','项目归档后仍可恢复，回收站保留成品和工程。',btn('import','导入小说…','plus','primary'))+
 `<div class="spread controls45"><input type="search" id="shelf45" placeholder="搜索项目或分组" value="${esc(shelf)}"><div class="seg">${['在制','已归档','回收站'].map((x,i)=>fb('tab:'+i,x,'',shelfTab===i?'on':'')).join('')}</div></div><div id="groups45">${shelves()}</div>`
}
document.addEventListener('toggle',e=>{
 if(e.target.matches?.('.shelf45'))collapsed45[e.target.open?'delete':'add'](e.target.firstChild.dataset.group)
},true)
document.addEventListener('input',e=>{if(e.target.id==='shelf45'){shelf=e.target.value;$('groups45').innerHTML=shelves()}})
document.addEventListener('change',e=>{if(e.target.id==='sort45'){castOrder=+e.target.value;paint(false)}})
async function pending45(dir=1){
 const q=P.pending
 if(!q.length)return notice('全书没有待确认台词')
 const pos=q.findIndex(([c,id])=>c===chapter&&L[idx]?.ids.includes(id))
 const t=q[pos<0?(dir<0?q.length-1:0):(pos+dir+q.length)%q.length]
 ins=true;await openChapter(...t);notice((q.indexOf(t)+1)+' / '+q.length+' 条待确认')
}
async function flowAction(k,t){
 let i=+t,name=projects[i]
 if(k==='confirm')return confirm45(L[idx].role,L[idx].emotion)
 if(k==='next'||k==='prev')return pending45(k==='next'?1:-1)
 if(k==='tab'){shelfTab=i;paint();return}
 if(inTask()||waiting)return notice('请等待当前制作完成')
 if(k==='rate')return edit({role:P.roles[i].id,speed:speedValue('rate45'+i)})
 if(k==='fx')return modal('全书 CPU 后期','<p>应用于当前项目所有跟随全书的角色。保留未处理 WAV，下一次制作复用原声缓存。</p>'+effects45(P.effects)+'<label><input id="defaultFX45" type="checkbox"> 同时设为今后导入小说的默认值</label>','应用','flow:applyFX')
 if(k==='applyFX')return edit({globalFX:readFX(),defaultFX:$('defaultFX45').checked})
 if(k==='group')return modal('项目分组',field('组名，留空取消分组',`<input id="sGroup" maxlength="40" value="${esc(library45.meta[name]?.group||'')}">`),'保存','flow:setGroup:'+i)
 if(k==='remove'){
 const p=await send('inspect45',{name});next45={name,rev:p.rev}
 return modal('移入回收站',`<p>项目与全部成品将一起移至本地回收站，可以恢复。</p>`+field('输入完整项目名确认　'+esc(name),'<input id="sConfirm">'),'移入回收站','flow:delete')
 }
 if(k==='delete'){
 await libraryOp('delete',{...next45,confirm:$('sConfirm').value})
 if(P?.name===next45.name){unload();P=null;L=[];C=[];job=null;chapter=1;S.mode=true}
 }else if(k==='restore')await libraryOp(k,{name:library45.trash[i]})
 else if(k==='archive')await libraryOp(k,{name,value:!library45.meta[name]?.archived})
 else if(k==='setGroup')await libraryOp('group',{name,value:$('sGroup').value})
 dlg.close();paint(false)
}
async function make45(one){
 const range=[+$('from').value+1,+$('to').value+1]
 if(range[0]>range[1])throw Error('结束章节早于起始章节')
 if(inTask()||waiting)return
 if((outputs[1]||outputs[2])&&!one&&(range[0]!==1||range[1]!==C.length))throw Error('局部制作请取消整书和分集导出')
 const quick=+$('path45').value===1
 if(!quick){
 const hit=P.pending.find(([c])=>range[0]<=c&&c<=range[1])
 if(hit){ins=true;await openChapter(...hit);return notice('精校制作前，请确认此处角色')}
 if(P.roles.some(r=>!byVoice(r.voice)&&r.chapters.some(c=>c>=range[0]&&c<=range[1]))){await go(2);return notice('请为所选章节的角色分配音色')}
 }else{
 const voice=B[+$('fallback45').value]?.id
 let name;waiting=true
 try{name=await rpc('quick45',{voice})}finally{waiting=false}
 if(name!==P.name){await libraryOp('list');await project(name)}
 }
 return start('produce',{range,outputs:one?[true,false,false]:outputs})
}

async function confirm45(role,emotion){
 const current=L[idx],pos=P.pending.findIndex(([c,id])=>c===chapter&&current.ids.includes(id))
 const target=pos>=0&&P.pending.length>1?P.pending[(pos+1)%P.pending.length]:null
 await edit({ids:current.ids,role,emotion})
 if(target)await openChapter(...target)
}
