'use strict';
(()=>{
 const $=id=>document.getElementById(id),clone=x=>JSON.parse(JSON.stringify(x));
 let original=null,current=null,originName='',ownTemplate=null,bundleRows=[],sortedRows=[],resultRows=[];
 const swordYiLevels={"1":{"id":"1","hpMax":"132","atk":"13","hit":"0.01","dodge":"0.01","critical":"0.01","lucky":"1","magRes":"0.01","toughness":"0.01"},"2":{"id":"2","hpMax":"236","atk":"23","hit":"0.01","dodge":"0.01","critical":"0.01","lucky":"1","magRes":"0.01","toughness":"0.01"},"3":{"id":"3","hpMax":"436","atk":"43","hit":"0.02","dodge":"0.02","critical":"0.02","lucky":"2","magRes":"0.02","toughness":"0.02"},"4":{"id":"4","hpMax":"696","atk":"69","hit":"0.02","dodge":"0.02","critical":"0.02","lucky":"2","magRes":"0.02","toughness":"0.02"},"5":{"id":"5","hpMax":"1016","atk":"101","hit":"0.03","dodge":"0.03","critical":"0.03","lucky":"3","magRes":"0.03","toughness":"0.03"},"6":{"id":"6","hpMax":"1396","atk":"139","hit":"0.03","dodge":"0.03","critical":"0.03","lucky":"3","magRes":"0.03","toughness":"0.03"},"7":{"id":"7","hpMax":"1836","atk":"183","hit":"0.04","dodge":"0.04","critical":"0.04","lucky":"4","magRes":"0.04","toughness":"0.04"},"8":{"id":"8","hpMax":"2336","atk":"233","hit":"0.04","dodge":"0.04","critical":"0.04","lucky":"4","magRes":"0.04","toughness":"0.04"},"9":{"id":"9","hpMax":"2896","atk":"289","hit":"0.05","dodge":"0.05","critical":"0.05","lucky":"5","magRes":"0.05","toughness":"0.05"},"10":{"id":"10","hpMax":"3796","atk":"379","hit":"0.05","dodge":"0.05","critical":"0.05","lucky":"5","magRes":"0.05","toughness":"0.05"}};
 const AWAKEN_SKILLS={"1106020":["地滚球","1106120","1106220","2","0"],"1106040":["推山移石","1106140","1106240","2","0"],"1106050":["振山撼地","1106150","1106250","2","0"],"1107020":["毒阵","1107120","1107220","1","0"],"1107040":["傀儡娃娃","1107140","1107240","1","0"],"1107050":["木魔舞","1107150","1107250","1","0"],"1108020":["腾云纵","1108120","1108220","2","0"],"1108040":["天眼标记","1108140","1108240","2","0"],"1108050":["归魂神灭","1108150","1108250","2","0"],"1109020":["覆海翻","1109120","1109220","1","0"],"1109040":["阴阳变","1109140","1109240","1","0"],"1109050":["雷魔诀","1109150","1109250","1","0"],"1101020":["烈焰闪","1101120","1101220","1","0"],"1101040":["汲元火眼","1101140","1101240","1","0"],"1101050":["火魔斩","1101150","1101250","1","0"],"1110020":["破空斩","1110120","1110220","2","0"],"1110040":["龙形剑","1110140","1110240","2","0"],"1110050":["龙吟四海","1110150","1110250","2","0"],"1102020":["灭神一击","1102120","1102220","2","0"],"1102040":["残影连打","1102140","1102240","2","0"],"1102050":["火猿出击","1102150","1102250","2","0"],"1111020":["兔影跃","1111120","1111220","1","0"],"1111040":["回元露","1111140","1111240","1","0"],"1111041":["回元露-满药剂","1111140","1111240","1","0"],"1111050":["炼毒魔瓮","1111150","1111250","1","4"],"1111051":["炼毒魔瓮-W向上","1111150","1111250","1","4"],"1103020":["水幻影","1103120","1103220","1","0"],"1103040":["天降甘露","1103140","1103240","1","0"],"1103050":["水魔爆","1103150","1103250","1","0"],"1112020":["星移月影","1112120","1112220","2","0"],"1112040":["月光诀","1112140","1112240","2","4"],"1112050":["月魔舞","1112150","1112250","2","0"],"1104020":["慈悲为怀","1104120","1104220","2","0"],"1104040":["灵光普照","1104140","1104240","2","0"],"1104050":["正法金刚","1104150","1104250","2","0"],"1113020":["风火冲刺","1113120","1113220","1","0"],"1113040":["火莲化身","1113140","1113240","1","0"],"1113050":["六臂连刺","1113150","1113250","1","0"],"1113051":["六臂连刺-变身","1113150","1113250","1","0"],"1105020":["战意怒吼","1105120","1105220","1","2"],"1105040":["土盾","1105140","1105240","1","0"],"1105050":["土魔刺","1105150","1105250","1","0"],"1114020":["天绫护体","1114120","1114220","2","0"],"1114040":["阴阳神剑","1114140","1114240","2","0"],"1114050":["震荡乾坤","1114150","1114250","2","0"],"1114051":["震荡乾坤2","1114150","1114250","2","0"],"1114053":["震荡乾坤4","1114150","1114250","2","0"],"1114052":["震荡乾坤3","1114150","1114250","2","0"]};
 const AWAKEN_NAMES={"1106120":"追影","1106220":"纵横","1106140":"磐石","1106240":"爆灭","1106150":"撼","1106250":"振","1107120":"剧毒","1107220":"回避","1107140":"恒","1107240":"迅","1107150":"空舞","1107250":"影月","1108120":"擅跃","1108220":"灵动","1108140":"爆","1108240":"恒","1108150":"凝","1108250":"汲","1109120":"锋锐","1109220":"震击","1109140":"恒","1109240":"万钧","1109150":"雷影","1109250":"凌刃","1101120":"腾云","1101220":"侵掠","1101140":"怒","1101240":"恒","1101150":"齐天","1101250":"灼烧","1110120":"天灭","1110220":"断翼","1110140":"恒","1110240":"泉","1110150":"游","1110250":"聚","1102120":"极","1102220":"空","1102140":"众","1102240":"捷","1102150":"动","1102250":"盾","1111120":"减免","1111220":"压制","1111140":"恢复","1111240":"魔甲","1111150":"蚀","1111250":"爆","1103120":"霜寒","1103220":"疾行","1103140":"精","1103240":"盾","1103150":"冰封","1103250":"通禅","1112120":"精","1112220":"影","1112140":"光威","1112240":"光袭","1112150":"精通","1112250":"月汲","1104120":"心","1104220":"众","1104140":"广","1104240":"精","1104150":"技","1104250":"恒","1113120":"疾","1113220":"焰","1113140":"速","1113240":"精","1113150":"守","1113250":"爆","1105120":"怒","1105220":"迅","1105140":"坚硬","1105240":"坚韧","1105150":"尖刺","1105250":"穿透","1114120":"恒","1114220":"防","1114140":"阴","1114240":"阳","1114150":"伤","1114250":"威"};
 const roles={2001:1,2006:1,2002:2,2007:2,2003:3,2008:3,2004:4,2009:4,2005:5,2010:5,20001:6,20006:6,20002:7,20007:7};
 const fields=[['atk','攻击'],['hpMax','生命'],['mpMax','魔法'],['dodge','闪避']];
 const matchFields=[...fields,['soulCritical','魂暴（魂击）'],['soulAtk','魂伤']];
 const tuneFields=[['atk','攻击',1],['hpMax','生命',1],['mpMax','魔法',1],['phyDef','防御',1],['hit','命中',100],['dodge','闪避',100],['critical','暴击',100],['toughness','韧性',100],['soulCritical','魂暴',100],['soulToughness','魂韧',100],['soulAtk','魂伤',100],['soulPhydef','魂抗',100]];
 const displayFields=tuneFields.map(([k,label])=>[k,label]),percentFields=new Set(tuneFields.filter(f=>f[2]===100).map(f=>f[0]));
 const need=(x,m)=>{if(!x)throw Error(m)};
 const say=(m,bad=false)=>{$('message').textContent=m;$('message').classList.toggle('bad',bad)};
 function validate(obj){
  const r=obj?.report;need(obj?.code===200&&r&&Number(r.copyId)===300109,'需要魔渊第九层完整录像响应');
  need(typeof r.cg==='string'&&r.cg.length>0,'缺少原始cg配置版本路径');
  need(r.sceneInfo&&Array.isArray(r.sceneInfo.playerInfos)&&r.sceneInfo.playerInfos.length===1,'仅支持单人完整录像');
  const w=r.sceneInfo.playerInfos[0],p=w.p1;need(p&&roles[p.charID]&&[1,2].includes(Number(p.professionType)),'角色或心法不明确');
  for(const[k]of fields)need(typeof p[k]==='number'&&Number.isFinite(p[k])&&p[k]>=0,'人物基础属性'+k+'须为非负有限数字');
  need(w.playerId!=null&&w.uid!=null&&p.equipments,'缺少人物身份或装备配置');
  need(Number.isInteger(r.sceneInfo.randomSeed)&&r.sceneInfo.randomSeed>=-2147483648&&r.sceneInfo.randomSeed<=2147483647,'种子必须是32位有符号整数');
  need(Array.isArray(r.frames)&&r.frames.length>0,'操作帧为空');let prev=-1;
  for(const f of r.frames){need(Number.isInteger(f.currFrame)&&f.currFrame>=prev,'操作帧必须按非负整数帧递增');prev=f.currFrame;
   for(const group of [f,...(f.frames||[])])for(const op of group.playerOper||[]){need(op.playerIdIndex===0,'单人操作playerIdIndex必须为0');need(Array.isArray(op.keys)&&op.keys.every(Number.isInteger),'按键必须是整数数组')}}
  need(Array.isArray(r.playerResult)&&r.playerResult.length===1,'缺少单人结果结构');return obj;
 }
 function decode(obj){let x=clone(obj.response||obj);if(x.sceneInfo&&!x.report)x={code:200,report:x};return validate(x)}
 function sums(p){const a=Object.fromEntries(displayFields.map(([k])=>[k,Number(p[k]||0)])),h=Number(p.professionType);
  for(const [slot,item]of Object.entries(p.equipments||{})){if(!item?.id||(h===2?['weapon','weaponMo']:['weaponTwo','weaponTwoMo']).includes(slot))continue;
   for(const row of [item,...(item.inlayInfo||[]),...(item.featherInfo||[]),...(item.yiPanInfo||[])])for(const[k]of displayFields)a[k]+=Number(row?.[k]||0)}
  for(const row of [swordYiLevels[String(p.swordYi?.lv)],p.swordYi?.attr])for(const[k]of displayFields)a[k]+=Number(row?.[k]||0);return a;
 }
 function awakenState(p){
  const map=new Map();
  for(const fs of (p&&p.fightSkills)||[]){
   const def=AWAKEN_SKILLS[String(fs.skillId)];
   if(!def)continue;
   const aw=fs.awaken;
   const aid=aw&&aw.skillId!=null?String(aw.skillId):'';
   const branch=aid===def[1]?1:aid===def[2]?2:0;
   map.set(String(fs.skillId),{name:def[0],branch,branchName:branch?AWAKEN_NAMES[aid]||aid:'',level:aw&&aw.level!=null?aw.level:null});
  }
  return map;
 }
 function awakenLabel(info){
  if(!info)return '未拥有';
  if(!info.branch)return '未觉醒';
  return '分支'+info.branch+'·'+info.branchName+(info.level!=null?' Lv'+info.level:'');
 }
 function awakenCompareText(p){
  const src=awakenState(p);
  const ownP=ownTemplate&&ownTemplate.p1;
  const comparable=!!ownP&&liveRoleMatches(p);
  if(!comparable){
   const lines=[];
   for(const info of src.values())lines.push('- '+info.name+'：'+awakenLabel(info));
   const why=!ownTemplate?'未导入自身完整快照':'自身快照角色/心法与录像不一致';
   return '技能觉醒（录像）：'+(lines.length?'\n'+lines.join('\n'):'录像中没有已配置分支的主动技能')+'\n（'+why+'，暂不能对比自身觉醒）';
  }
  const own=awakenState(ownP);
  const ids=Array.from(new Set([...src.keys(),...own.keys()]));
  if(!ids.length)return '技能觉醒对比：录像和自身均无已配置分支的主动技能。';
  const lines=[];let total=0,same=0;
  for(const id of ids){
   const s=src.get(id),o=own.get(id),name=(s||o).name;
   const eq=!!(s&&o&&s.branch===o.branch);
   if(s&&o){total++;if(eq)same++;}
   lines.push('- '+name+'：录像 '+awakenLabel(s)+' ｜ 自身 '+awakenLabel(o)+(s&&o?(eq?'（一致）':'（不同）'):''));
  }
  return '技能觉醒对比（录像 ｜ 自身）：共'+total+'项，一致'+same+'项，不同'+(total-same)+'项\n'+lines.join('\n');
 }
 function render(){if(!current)return;const r=current.report,p=r.sceneInfo.playerInfos[0];$('seed').value=r.sceneInfo.randomSeed;$('player').value=JSON.stringify(p,null,2);$('frames').value=JSON.stringify(r.frames,null,2);
  $('baseFields').replaceChildren();for(const[k,label]of fields){const l=document.createElement('label');l.textContent=label+'基础值 ';const input=document.createElement('input');input.type='number';input.step='any';input.value=p.p1[k]||0;input.onchange=()=>{try{const w=JSON.parse($('player').value),v=Number(input.value);need(Number.isFinite(v)&&v>=0,'基础属性必须是非负数字');w.p1[k]=v;$('player').value=JSON.stringify(w,null,2)}catch(e){say(e.message,true)}};l.append(input);$('baseFields').append(l)}
  $('summary').textContent=`来源：${originName}\n人物：${p.name||'未命名'}，${Number(p.p1.professionType)===2?'第二':'第一'}心法\n配置：${r.cg}\n种子：${r.sceneInfo.randomSeed}\n记录：${r.frames.length}条，终点${r.frames.at(-1).currFrame}帧\n状态：草稿；尚未在客户端验证` + '\n\n' + awakenCompareText(p.p1);
  const a=sums(original.report.sceneInfo.playerInfos[0].p1),b=sums(p.p1);$('stats').replaceChildren();for(const[k,label]of displayFields){const row=document.createElement('tr');for(const v of[label,percentFields.has(k)?(a[k]*100).toFixed(2)+'%':a[k].toFixed(2),percentFields.has(k)?(b[k]*100).toFixed(2)+'%':b[k].toFixed(2),percentFields.has(k)?((b[k]-a[k])*100).toFixed(2)+'个百分点':(b[k]-a[k]).toFixed(2)]){const cell=document.createElement('td');cell.textContent=v;row.append(cell)}$('stats').append(row)}fillAbsoluteDefaults()}
 function apply(){need(current,'请先导入录像');const next=clone(current);next.report.sceneInfo.randomSeed=Number($('seed').value);next.report.sceneInfo.playerInfos=[JSON.parse($('player').value)];next.report.frames=JSON.parse($('frames').value);validate(next);current=next;return next}
 function download(value,name){const url=URL.createObjectURL(new Blob([JSON.stringify(value,null,2)],{type:'application/json'})),a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
 function guarded(fn){return async()=>{try{await fn()}catch(e){say(e.message,true)}}}
 $('load').onchange=guarded(async()=>{const f=$('load').files[0];if(!f)return;if(current&&!confirm('替换当前草稿？请先导出需要保留的修改。'))return;const x=decode(JSON.parse(await f.text()));original=clone(x);current=clone(x);originName=f.name;render();say('已载入原始录像。结构检查通过，不代表原人物能复原。')});
 $('apply').onclick=guarded(()=>{apply();render();say('编辑已应用，结构检查通过；运行结果待客户端验证。')});
 $('reset').onclick=()=>{if(original&&confirm('恢复导入时的原始数据？')){current=clone(original);render();say('已恢复原始草稿')}};
 function applyOwn(sourceResponse,template){let x=clone(template);
  need(x.p1&&Object.prototype.hasOwnProperty.call(x.p1,'swordYi'),'自身快照缺少剑意上下文，请用修复版重新进入存档、读取并导出；旧数据不能用于完整自身属性验证');
  need(x.p1&&x.playerId!=null&&x.uid!=null&&x.name!=null&&x.vipLevel!=null,'需要包含p1、uid、playerId、name、vipLevel的完整人物包装；仅登录curRecord不足');
  const n=clone(sourceResponse),source=n.report.sceneInfo.playerInfos[0],old=source.p1,p=x.p1;need(roles[old.charID]===roles[p.charID]&&Number(old.professionType)===Number(p.professionType),'必须同角色、同心法');
  const binding=Number(p.professionType)===2?'keyBoardTwo':'keyBoard',from=new Map((old[binding]||[]).map(k=>[Number(k.keyCode),Number(k.ac)])),to=new Map((p[binding]||[]).map(k=>[Number(k.ac),Number(k.keyCode)]));need(from.size&&to.size,'缺少按键映射');
  for(const frame of n.report.frames)for(const group of[frame,...(frame.frames||[])])for(const op of group.playerOper||[]){need(!op.objs?.length,'暂不支持物体操作转换');op.keys=op.keys.map(k=>{const up=k>300,base=up?k-300:k;if(!from.has(base))return k;need(to.has(from.get(base)),'自己的按键缺少对应技能动作');return to.get(from.get(base))+(up?300:0)})}
  x.diff=clone(source.diff);n.report.sceneInfo.playerInfos=[x];n.report.playerResult[0].playerId=x.playerId;return validate(n);
 }
 $('own').onchange=guarded(async()=>{const f=$('own').files[0];if(!f)return;let x=JSON.parse(await f.text());const meta=x;for(const k of ['wrapper','userdata','curRecord','info'])if(x[k]){x=x[k];break}
  need(x.p1&&x.playerId!=null&&x.uid!=null&&x.name!=null&&x.vipLevel!=null,'需完整人物包装，不接受缺少身份字段的curRecord');ownTemplate=clone(x);const panel=meta.panelAtRead; $('ownSnapshotInfo').textContent=panel?'读取时原生面板（独立于下方静态汇总）：\n'+displayFields.map(([k,label])=>label+'：'+(panel[k]==null?'未提供':percentFields.has(k)?(Number(panel[k])*100).toFixed(2)+'%':Number(panel[k]).toFixed(2))).join('\n')+'\n读取时间：'+new Date(panel.capturedAtMs).toLocaleString()+'\n剑意上下文：'+(x.p1.swordYi!=null?'已附带':'缺失，请重新采集'):'旧快照没有原生面板校验值，请重新采集。';
  if(current){current=applyOwn(apply(),x);render()}renderBatch();say('已载入自身快照并刷新候选排序；当前同角色录像可应用此快照，尚未运行。')});
 $('save').onclick=guarded(()=>{const n=clone(apply());n.report.lab={mode:'research_json_draft',runtimeValidated:false,sourceReportId:original.report.reportId};n.report.sceneInfo.score=0;for(const p of n.report.playerResult)Object.assign(p,{result:0,bossHp:1,life:0,param:'local_unverified'});download({format:'zm4-research-input-v1',clientVersion:5950,response:n},'zm4_research_input.json');say('已导出。下一步在游戏内JSON研究室导入运行，结束后导出结果。')});
 $('draft').onclick=guarded(()=>{apply();localStorage.setItem('zm4-research-draft-v1',JSON.stringify({original,current,originName}));say('草稿保存在当前浏览器，不含运行结果。')});
 $('restore').onclick=guarded(()=>{const d=JSON.parse(localStorage.getItem('zm4-research-draft-v1'));need(d,'没有保存的草稿');validate(d.original);validate(d.current);original=d.original;current=d.current;originName=d.originName||'浏览器草稿';render();say('已恢复草稿，尚未运行验证。')});
 function checkResult(x){const input=decode(x.input),a=x.assessment;need(a&&a.known===true&&a.reason==='native_replay_complete'&&typeof a.win==='boolean','没有可确认的原生终局');need(a.reportId===input.report.reportId,'输入与结果录像身份不一致');need(a.scoreSubmitted===false,'缺少本地未提交标记');need(a.bossCount>0&&a.playerHp>=0&&a.bossHp>=0,'终局字段不完整');need(a.win===(a.bossHp<=0&&a.playerHp>0&&!a.playerDead),'终局胜负字段冲突');return {input,a}}
 function parsedResult(row,index){const label=String(row.label||''),variant=/\[自身属性\]|【自身属性】/.test(label)?'own':/\[原属性\]|【原属性】/.test(label)?'original':/自身原属性|攻击[+-]|生命[+-]|魔法[+-]|闪避[+-]|魂伤[+-]|魂抗[+-]/.test(label)?'custom':'unknown';try{const{input,a}=checkResult(row);return {raw:row,index:index+1,label:label||input.report.reportId,variant,status:a.win?'win':'loss',seed:input.report.sceneInfo.randomSeed,playerHp:a.playerHp,bossHp:a.bossHp,logicFrame:a.logicFrame,reportId:input.report.reportId}}catch(e){return {index:index+1,label:label||'未命名',variant,status:'unknown',error:e.message}}}
 function filteredResultRows(){const f=$('resultFilter').value;return resultRows.filter(r=>f==='all'||f==='ownWin'&&r.variant==='own'&&r.status==='win'||f==='win'&&r.status==='win'||f==='own'&&r.variant==='own'||f==='loss'&&r.status==='loss'||f==='unknown'&&r.status==='unknown')}
 function renderResults(){const options=$('liveResult');options.replaceChildren();resultRows.forEach((r,i)=>{if(r.variant==='own'&&r.status==='win'){const o=document.createElement('option');o.value=i;o.textContent=r.label+' · 种子'+r.seed+' · 剩血'+r.playerHp;options.append(o)}});const shown=filteredResultRows(),count=status=>resultRows.filter(r=>r.status===status).length,ownWins=resultRows.filter(r=>r.variant==='own'&&r.status==='win').length;const text=shown.map(r=>`${r.index}. ${r.label}：${r.status==='unknown'?'未确认（'+r.error+'）':(r.status==='win'?'本地击杀':'未击杀')+'；种子 '+r.seed+'；人物剩血 '+r.playerHp+'；Boss剩血 '+r.bossHp+'；结束逻辑帧 '+r.logicFrame}`);$('resultText').textContent=`共${resultRows.length}段：击杀${count('win')}，未击杀${count('loss')}，未确认${count('unknown')}；其中自身属性击杀${ownWins}段。\n当前筛选显示${shown.length}段。未返回结果不计败场；本地结果不是服务器成绩。\n`+(text.length?text.join('\n'):'没有符合当前筛选的记录。没有“自身属性”标签的记录不会推定为自身属性，可切换“全部击杀”查看。')}

 function buildLiveInput(response,name,sourceAssessment){
  const input=decode(response),r=input.report,p=r.sceneInfo.playerInfos[0].p1,schedule={};let events=0;
  need(r.sceneInfo.playerInfos[0].p1.charID!=null,'缺少人物身份');
  for(const f of r.frames)for(const op of f.playerOper||[]){need(!op.objs?.length,'暂不支持物体操作');for(const key of op.keys){(schedule[String(f.currFrame)]??=[]).push({key});events++}}
  const heart=Number(p.professionType),keyboard=Object.fromEntries((p[heart===2?'keyBoardTwo':'keyBoard']||[]).map(k=>[String(k.keyCode),Number(k.ac)]));need(Object.keys(keyboard).length,'缺少动作键位');
  const bases={2001:2006,2002:2007,2003:2008,2004:2009,2005:2010,20001:20006,20002:20007};const charID=heart===2?(bases[p.charID]||Number(p.charID)):Number(p.charID);
  return {format:'zm4-live-input-v1',clientVersion:5950,copyId:300109,forceSeed:false,
   sourceAssessment:sourceAssessment||{mode:'direct_operation_replay',runtimeValidated:false},
   sample:{name:name||r.reportId||'操作回放',reportId:r.reportId,seed:r.sceneInfo.randomSeed,charID,heart,endFrame:r.frames.at(-1).currFrame,keyboard,schedule,events}};
 }
 function liveSampleSignature(sample){return JSON.stringify([sample.keyboard,sample.schedule])}
 function operationSignature(response){
  const r=response.report,p=r.sceneInfo.playerInfos[0].p1,heart=Number(p.professionType);
  const keyboard=Object.fromEntries((p[heart===2?'keyBoardTwo':'keyBoard']||[]).map(k=>[String(k.keyCode),Number(k.ac)]));
  const schedule={};for(const f of r.frames)for(const op of f.playerOper||[])for(const key of op.keys){(schedule[String(f.currFrame)]??=[]).push({key:Number(key)})}
  return liveSampleSignature({keyboard,schedule});
 }
 function randomInt(min,max){return min+Math.floor(Math.random()*(max-min+1))}
 function jitterLiveSample(live,jitterFrames,variantIndex,attempt){
  const base=live.sample,frames=Object.keys(base.schedule).map(Number).sort((a,b)=>a-b);need(frames.length,'操作帧为空');
  const tail=Math.max(0,Number(base.endFrame)-frames[frames.length-1]);
  const schedule={};let prev=-1;
  for(const f of frames){
   let nf=Math.max(0,f+randomInt(-jitterFrames,jitterFrames));
   if(nf<prev)nf=prev;
   (schedule[String(nf)]??=[]).push(...base.schedule[String(f)].map(ev=>({key:Number(ev.key)})));
   prev=nf;
  }
  return {...base,name:base.name+' [抖动'+variantIndex+']',reportId:base.reportId+'_jit'+variantIndex,
   sourceReportId:base.reportId,sourceName:base.name,endFrame:Math.max(...Object.keys(schedule).map(Number))+tail,
   schedule,jitter:{frames:jitterFrames,variant:variantIndex,attempt:attempt||0,sourceReportId:base.reportId}};
 }
 function makeJitterVariants(liveBases,jitterFrames,perSource){
  const signatures=new Set(liveBases.map(x=>liveSampleSignature(x.sample))),out=[];
  for(const live of liveBases){
   let made=0;
   for(let attempt=0;attempt<200&&made<perSource;attempt++){
    const cand=jitterLiveSample(live,jitterFrames,made+1,attempt),sig=liveSampleSignature(cand);
    if(signatures.has(sig))continue;
    signatures.add(sig);out.push(cand);made++;
   }
   need(made===perSource,'操作帧过少或抖动幅度不足，无法为「'+live.sample.name+'」生成'+perSource+'个不同变体（已生成'+made+'个）');
  }
  return out;
 }
 const DUMMY_KEYS=[250,251,252,253,254,255];
 function insertDummyKeys(live,dummyCount,variantIndex,attempt){
  const base=live.sample,avail=DUMMY_KEYS.filter(k=>!Object.prototype.hasOwnProperty.call(base.keyboard||{},String(k)));
  need(avail.length,'缺少可用的未绑定无效键码');
  const schedule=JSON.parse(JSON.stringify(base.schedule)),endFrame=Number(base.endFrame),inserted=[];
  need(Number.isInteger(endFrame)&&endFrame>=0,'结束帧异常');
  for(let i=0;i<dummyCount;i++){
   const frame=randomInt(0,endFrame),code=avail[randomInt(0,avail.length-1)];
   (schedule[String(frame)]??=[]).push({key:code},{key:code+300});
   inserted.push({frame,key:code});
  }
  return {...base,name:base.name+' [无效键'+variantIndex+']',reportId:base.reportId+'_dum'+variantIndex,
   sourceReportId:base.reportId,sourceName:base.name,endFrame,schedule,events:Number(base.events)+dummyCount*2,
   dummyKeys:{count:dummyCount,variant:variantIndex,attempt:attempt||0,sourceReportId:base.reportId,keys:DUMMY_KEYS.slice(),inserted}};
 }
 function makeDummyVariants(liveBases,dummyCount,perSource){
  const signatures=new Set(liveBases.map(x=>liveSampleSignature(x.sample))),out=[];
  for(const live of liveBases){
   let made=0;
   for(let attempt=0;attempt<300&&made<perSource;attempt++){
    const cand=insertDummyKeys(live,dummyCount,made+1,attempt),sig=liveSampleSignature(cand);
    if(signatures.has(sig))continue;
    signatures.add(sig);out.push(cand);made++;
   }
   need(made===perSource,'无法为「'+live.sample.name+'」生成'+perSource+'个不同的无效按键变体（已生成'+made+'个）');
  }
  return out;
 }
 function dedupeCandidateRows(rows,exclude){
  if(!exclude)return {rows,skipped:0};
  const seen=new Set(),kept=[];let skipped=0;
  for(const e of rows){const sig=e.operationSignature||operationSignature(e.response);if(seen.has(sig)){skipped++;continue}seen.add(sig);kept.push(e)}
  return {rows:kept,skipped};
 }
 function markDuplicate(sample,row){
  if(!row?.cloneOf)return;
  const name=row.cloneOf.metadata.name||row.cloneOf.response.report.sceneInfo.playerInfos[0].name||row.cloneOf.response.report.reportId;
  sample.duplicateOf={name,reportId:row.cloneOf.response.report.reportId};
 }
 function liveRoleMatches(p){
  if(!ownTemplate)return true;
  const own=ownTemplate.p1;
  return !!own&&roles[p.charID]===roles[own.charID]&&Number(p.professionType)===Number(own.professionType);
 }
 function selectedCandidates(){
  return Array.from($('candidates').options).filter(o=>o.selected).map(o=>sortedRows[Number(o.value)]).filter(Boolean);
 }
 function firstSelectedCandidate(){return selectedCandidates()[0]}
 $('exportLiveCurrent').onclick=guarded(()=>{
  const n=apply(),r=n.report,p=r.sceneInfo.playerInfos[0].p1;need(liveRoleMatches(p),'当前录像与自身快照角色/心法不一致');
  const live=buildLiveInput(n,originName||r.reportId);download(live,'zm4_live_input_'+live.sample.seed+'.json');
  say('已导出当前操作帧的实战JSON。它不包含任何人物属性，实战时使用你当前角色的实时属性与服务器本局种子，只套用这份按键时序；需同角色、同心法。游戏主城点“导入回放/实战JSON”，再点“实战：持续预备/取消”并手动进入第九层。');
 });
 $('exportLiveCandidate').onclick=guarded(()=>{
  const e=firstSelectedCandidate();need(e,'请先导入批量录像包并选择候选');
  const p=e.response.report.sceneInfo.playerInfos[0].p1;need(liveRoleMatches(p),'选中录像与自身快照角色/心法不一致');
  const name=e.metadata.name||e.response.report.sceneInfo.playerInfos[0].name;
  const live=buildLiveInput(e.response,name);markDuplicate(live.sample,e);download(live,'zm4_live_input_'+live.sample.seed+'.json');
  const cloneName=e.cloneOf&&(e.cloneOf.metadata.name||e.cloneOf.response.report.sceneInfo.playerInfos[0].name||e.cloneOf.response.report.reportId);
  say('已导出该玩家操作的实战JSON。它不包含对方属性，实战时使用你自身实时属性与服务器本局种子，只套用对方按键时序；需同角色、同心法。游戏主城点“导入回放/实战JSON”，再点“实战：持续预备/取消”并手动进入第九层。'+(e.cloneOf?' 注意：该候选与「'+cloneName+'」操作签名完全相同，已在JSON中标记duplicateOf。':''));
 });
 $('exportLiveMulti').onclick=guarded(()=>{
  const selected=selectedCandidates();need(selected.length>=2,'请先在候选列表中按住 Ctrl 或 Shift 至少选择 2 种打法');
  const d=dedupeCandidateRows(selected,$('excludeClones').checked);need(d.rows.length>=1,'排除同操作复刻后没有可导出的打法');
  const lives=d.rows.map(e=>{const live=buildLiveInput(e.response,e.metadata.name||e.response.report.sceneInfo.playerInfos[0].name);markDuplicate(live.sample,e);return live});
  const first=lives[0].sample;need(lives.every(x=>x.sample.charID===first.charID&&x.sample.heart===first.heart),'所选打法必须是同一角色、同一心法');
  need(liveRoleMatches(d.rows[0].response.report.sceneInfo.playerInfos[0].p1),'选中录像与自身快照角色/心法不一致');
  download({format:'zm4-live-input-bundle-v1',clientVersion:5950,copyId:300109,forceSeed:false,
   sourceAssessment:{mode:'direct_operation_replay_bundle',runtimeValidated:false,count:lives.length,excludedClones:d.skipped},
   samples:lives.map(x=>x.sample)},'zm4_live_input_bundle_'+lives.length+'.json');
  say('已导出'+lives.length+'种打法的实战JSON'+(d.skipped?`（已排除${d.skipped}份同操作复刻）`:'')+'。游戏主城导入后，每次开局会在这'+lives.length+'种操作里随机抽取一种；需同角色、同心法。');
 });
 $('exportLiveJitter').onclick=guarded(()=>{
  const selected=selectedCandidates();need(selected.length>=1,'请先在候选列表中按住 Ctrl 或 Shift 选择至少1个打法');
  const jRaw=$('jitterFrames').value.trim(),cRaw=$('jitterCount').value.trim(),jitterFrames=Number(jRaw),perSource=Number(cRaw);
  need(jRaw!==''&&Number.isInteger(jitterFrames)&&jitterFrames>=1&&jitterFrames<=10,'抖动幅度须为1—10的整数帧');
  need(cRaw!==''&&Number.isInteger(perSource)&&perSource>=1&&perSource<=20,'每份变体数须为1—20的整数');
  need(selected.length<=50,'一次最多选择50个来源打法');
  const d=dedupeCandidateRows(selected,$('excludeClones').checked);need(d.rows.length>=1,'排除同操作复刻后没有可导出的打法');
  need(d.rows.length*perSource<=300,'导出的变体总数不能超过300');
  const liveBases=d.rows.map(e=>{const live=buildLiveInput(e.response,e.metadata.name||e.response.report.sceneInfo.playerInfos[0].name);markDuplicate(live.sample,e);return live});
  const first=liveBases[0].sample;need(liveBases.every(x=>x.sample.charID===first.charID&&x.sample.heart===first.heart),'所选打法必须是同一角色、同一心法');
  need(liveRoleMatches(d.rows[0].response.report.sceneInfo.playerInfos[0].p1),'选中录像与自身快照角色/心法不一致');
  const samples=makeJitterVariants(liveBases,jitterFrames,perSource);
  download({format:'zm4-live-input-bundle-v1',clientVersion:5950,copyId:300109,forceSeed:false,
   sourceAssessment:{mode:'jittered_operation_replay_bundle',runtimeValidated:false,count:samples.length,sources:liveBases.length,jitterFrames,variantsPerSource:perSource,excludedClones:d.skipped},
   samples},'zm4_live_input_jitter_'+samples.length+'.json');
  say(`已导出${samples.length}份随机抖动变体（${liveBases.length}份来源×每份${perSource}个，±${jitterFrames}帧）`+(d.skipped?`，排除${d.skipped}份同操作复刻`:'')+'。游戏主城导入后每局随机抽取一种；每份已附带sourceReportId与jitter来源标记并按帧微调时序；是否仍能击杀需先在研究室连测或实战验证。');
 });
 $('exportLiveDummy').onclick=guarded(()=>{
  const selected=selectedCandidates();need(selected.length>=1,'请先在候选列表中按住 Ctrl 或 Shift 选择至少1个打法');
  const dRaw=$('dummyCount').value.trim(),cRaw=$('jitterCount').value.trim(),dummyCount=Number(dRaw),perSource=Number(cRaw);
  need(dRaw!==''&&Number.isInteger(dummyCount)&&dummyCount>=1&&dummyCount<=50,'每份插入无效按键数须为1—50的整数');
  need(cRaw!==''&&Number.isInteger(perSource)&&perSource>=1&&perSource<=20,'每份变体数须为1—20的整数');
  need(selected.length<=50,'一次最多选择50个来源打法');
  const d=dedupeCandidateRows(selected,$('excludeClones').checked);need(d.rows.length>=1,'排除同操作复刻后没有可导出的打法');
  need(d.rows.length*perSource<=300,'导出的变体总数不能超过300');
  const liveBases=d.rows.map(e=>{const live=buildLiveInput(e.response,e.metadata.name||e.response.report.sceneInfo.playerInfos[0].name);markDuplicate(live.sample,e);return live});
  const first=liveBases[0].sample;need(liveBases.every(x=>x.sample.charID===first.charID&&x.sample.heart===first.heart),'所选打法必须是同一角色、同一心法');
  need(liveRoleMatches(d.rows[0].response.report.sceneInfo.playerInfos[0].p1),'选中录像与自身快照角色/心法不一致');
  const samples=makeDummyVariants(liveBases,dummyCount,perSource);
  download({format:'zm4-live-input-bundle-v1',clientVersion:5950,copyId:300109,forceSeed:false,
   sourceAssessment:{mode:'dummy_key_operation_replay_bundle',runtimeValidated:false,count:samples.length,sources:liveBases.length,dummyPerVariant:dummyCount,variantsPerSource:perSource,dummyKeyCodes:DUMMY_KEYS,excludedClones:d.skipped},
   samples},'zm4_live_input_dummy_'+samples.length+'.json');
  say(`已导出${samples.length}份无效按键变体（${liveBases.length}份来源×每份${perSource}个，每份插入${dummyCount}对）`+(d.skipped?`，排除${d.skipped}份同操作复刻`:'')+'。原有事件帧号、顺序与+/-按住时长不变，仅在随机帧追加未绑定键码250—255的空操作；每份附带sourceReportId与dummyKeys来源标记。游戏主城导入后每局随机抽取一种；是否仍能击杀需先在研究室连测或实战验证。');
 });
 $('exportLive').onclick=guarded(()=>{
  need($('liveResult').value!=='','尚无自身属性击杀结果');const row=resultRows[Number($('liveResult').value)];need(row?.variant==='own'&&row.status==='win','请选择自身属性击杀结果');
  const {input,a}=checkResult(row.raw),live=buildLiveInput(input,row.label,a);
  download(live,'zm4_live_input_'+live.sample.seed+'.json');
  say('已导出实战操作。游戏主城点击导入JSON，选择此文件，点击实战预备后手动挑战；实战种子由服务器生成，本地成功不保证实战成功。');
 });
 $('resultFilter').onchange=renderResults;
 $('exportFilteredResults').onclick=guarded(()=>{need(resultRows.length,'请先导入客户端结果JSON');download({format:'zm4-filtered-result-summary-v1',clientVersion:5950,filter:$('resultFilter').value,total:resultRows.length,rows:filteredResultRows(),scoreSubmitted:false},'zm4_filtered_result_summary.json');say('已导出筛选明细；这是摘要，不是可播放的录像队列。')});
 $('result').onchange=guarded(async()=>{const f=$('result').files[0];if(!f)return;const x=JSON.parse(await f.text());need(x.clientVersion===5950,'客户端版本不匹配');
  if(x.format==='zm4-research-batch-results-v1'){need(Array.isArray(x.results),'缺少批量结果');resultRows=x.results.map((row,i)=>parsedResult(row,Number.isInteger(row.index)?row.index:i));$('resultFilter').value='ownWin';renderResults();say('已读取批量结果，默认仅显示自身属性击杀，可切换筛选。');return}
  need(x.format==='zm4-research-result-v1','不是本研究室结果文件');resultRows=[parsedResult(x,0)];$('resultFilter').value='all';renderResults();say('已读取单份结果；无方案标签时不会推定为自身属性。')});
 function matchDifferenceText(e){const a=e.sourceStats,b=e.ownStats;if(!b)return '';return matchFields.filter(([k])=>['atk','dodge','hpMax','mpMax','soulCritical','soulAtk'].includes(k)).map(([k,label])=>{const ratio=percentFields.has(k),scale=ratio?100:1,unit=ratio?'%':'',d=(b[k]-a[k])*scale;return label+'：录像'+(a[k]*scale).toFixed(2)+unit+' / 自身'+(b[k]*scale).toFixed(2)+unit+'，自身－录像'+(d>=0?'+':'')+d.toFixed(2)+(ratio?'个百分点':'')+'，相对差距'+(Math.abs(b[k]-a[k])/Math.max(Math.abs(a[k]),1e-9)*100).toFixed(2)+'%'}).join('；')}
 function matchWeights(){const weights={};for(const[k,label]of matchFields){const raw=$('weight_'+k).value,v=Number(raw);need(raw.trim()!==''&&Number.isFinite(v)&&v>=0,label+'权重必须是非负有限数字');weights[k]=v}need(Object.values(weights).some(v=>v>0),'至少一项匹配权重须大于0');return weights}
 function renderBatch(){const weights=matchWeights(),total=Object.values(weights).reduce((a,b)=>a+b,0),own=ownTemplate?.p1;
  const eligible=bundleRows.filter(e=>!own||(roles[e.response.report.sceneInfo.playerInfos[0].p1.charID]===roles[own.charID]&&Number(e.response.report.sceneInfo.playerInfos[0].p1.professionType)===Number(own.professionType)));
  sortedRows=eligible.map(e=>{const p=e.response.report.sceneInfo.playerInfos[0].p1,a=sums(p),b=own?sums(own):null;const distance=b?matchFields.reduce((n,[k])=>n+weights[k]*Math.abs(a[k]-b[k])/Math.max(Math.abs(a[k]),1e-9),0)/total:0;return {...e,distance,sourceStats:a,ownStats:b}});
  sortedRows.sort((a,b)=>{if(own&&a.distance!==b.distance)return a.distance-b.distance;return Number(b.metadata.score||0)-Number(a.metadata.score||0)||(a.metadata.rank??Infinity)-(b.metadata.rank??Infinity)});
  const sigFirst=new Map();sortedRows.forEach(e=>{e.operationSignature=operationSignature(e.response);const first=sigFirst.get(e.operationSignature);e.cloneOf=first||null;if(!first)sigFirst.set(e.operationSignature,e)});
  const duplicateCount=sortedRows.filter(e=>e.cloneOf).length;
  $('candidates').replaceChildren();sortedRows.forEach((e,i)=>{const o=document.createElement('option');o.value=i;o.textContent=`匹配第${i+1} · ${e.metadata.name||e.response.report.sceneInfo.playerInfos[0].name} · 官方${Number.isInteger(e.metadata.rank)?'第'+(e.metadata.rank+1)+'名':'名次未记录'} · ${e.metadata.score??'得分未记录'} · ${Number(e.response.report.sceneInfo.playerInfos[0].p1.professionType)===2?'第二':'第一'}心法${own?' · 加权差距'+(e.distance*100).toFixed(2)+'%（越小越接近） · '+matchDifferenceText(e):''}${e.cloneOf?' · ⚠同操作复刻(同「'+(e.cloneOf.metadata.name||e.cloneOf.response.report.sceneInfo.playerInfos[0].name||e.cloneOf.response.report.reportId)+'」)':''}`;$('candidates').append(o)});
  $('candidates').selectedIndex=-1;renderMatchDetails();$('bundleInfo').textContent=`已载入${bundleRows.length}份，当前角色/心法匹配${sortedRows.length}份。${own?'按加权属性差距排序；相同时再比较得分、官方名次。':'尚无自身快照，暂按得分、官方名次展示。'}${duplicateCount?'其中'+duplicateCount+'份与排序更前的候选操作签名完全一致（已标⚠同操作复刻）。':''}匹配差距不是胜率；均待原生回放验证。`;
 }
 function renderMatchDetails(){const e=firstSelectedCandidate();$('matchDetails').textContent=e?(ownTemplate?matchDifferenceText(e).split('；').join('\n'):'导入自身快照后显示攻击、闪避、生命、魔法、魂暴（魂击）、魂伤的双方数值与差距。')+'\n\n'+awakenCompareText(e.response.report.sceneInfo.playerInfos[0].p1):'尚无选中的候选。'}
 $('candidates').onchange=renderMatchDetails;
 function loadCandidate(){need(sortedRows.length,'请先导入录像包');const e=firstSelectedCandidate();need(e,'请选择候选');if(current&&!confirm('载入此候选原始录像？未保存的单份草稿会被替换。'))return;original=clone(e.response);current=clone(e.response);originName=e.metadata.name||e.response.report.reportId;render();say('已载入候选原始录像，可应用自身快照或编辑后导出。')}
 $('bundle').onchange=guarded(async()=>{const f=$('bundle').files[0];if(!f)return;const x=JSON.parse(await f.text());need(x.format==='zm4-replay-bundle-v1'&&x.clientVersion===5950&&Array.isArray(x.reports),'不是本研究室批量录像包');const seen=new Set(),rows=[];let skipped=0;for(const row of x.reports){try{const response=decode(row.response),id=response.report.reportId;if(seen.has(id))continue;seen.add(id);const m=clone(row.metadata||{});if(m.rank!=null)m.rank=Number(m.rank);rows.push({metadata:m,response})}catch{skipped++}}bundleRows=rows;renderBatch();say(`已导入${rows.length}份，跳过${skipped}份结构不完整记录；原生回放尚未验证。`)});
 $('sortBatch').onclick=guarded(renderBatch);$('loadCandidate').onclick=guarded(loadCandidate);
 $('applyOwn').onclick=guarded(()=>{need(ownTemplate,'请先导入自身完整快照');current=applyOwn(apply(),ownTemplate);render();say('已应用自身快照，尚未运行。')});
 function draftResponse(response){const n=clone(response);n.report.lab={mode:'research_json_draft',runtimeValidated:false,sourceReportId:n.report.reportId};n.report.sceneInfo.score=0;for(const p of n.report.playerResult)Object.assign(p,{result:0,bossHp:1,life:0,param:'local_unverified'});return n}
 $('exportQueue').onclick=guarded(()=>{
  const picked=selectedCandidates();need(picked.length<=100,'一次最多导出 100 个打法');
  const usedSelection=picked.length>0;let rows=picked;
  if(!usedSelection){renderBatch();const count=Number($('queueCount').value);need(Number.isInteger(count)&&count>=1&&count<=100,'导出份数须为1—100');need(sortedRows.length,'没有可导出的候选');rows=sortedRows.slice(0,count);}
  const samples=[];for(const e of rows){const name=e.metadata.name||e.response.report.sceneInfo.playerInfos[0].name||e.response.report.reportId;samples.push({label:name+' [原属性]',metadata:e.metadata,response:draftResponse(e.response)});if(ownTemplate)samples.push({label:name+' [自身属性]',metadata:e.metadata,response:draftResponse(applyOwn(e.response,ownTemplate))})}
  download({format:'zm4-research-queue-v1',clientVersion:5950,matchWeights:matchWeights(),orderPolicy:usedSelection?'selected_candidates':'weighted_attributes_first',runtimeValidated:false,samples},'zm4_research_queue.json');
  say(`已导出${rows.length}个打法共${samples.length}段本地队列${usedSelection?'（仅选中项）':'（按排序前'+rows.length+'份）'}。在游戏研究室导入，开启连测后运行；不是实战脚本。`);
 });
 $('exportSelectedCompare').onclick=guarded(()=>{
  const rows=selectedCandidates();need(rows.length>=1,'请先导入批量录像包，在候选列表中按住 Ctrl 或 Shift 选择 1 个或多个打法');need(rows.length<=100,'一次最多导出 100 个打法');
  need(ownTemplate,'请先导入自己的完整快照，才能生成[原属性]/[自身属性]同种子对比录像');
  const samples=[];
  for(const e of rows){
   const name=e.metadata.name||e.response.report.sceneInfo.playerInfos[0].name||e.response.report.reportId;
   samples.push({label:name+' [原属性]',metadata:e.metadata,response:draftResponse(e.response)});
   samples.push({label:name+' [自身属性]',metadata:e.metadata,response:draftResponse(applyOwn(e.response,ownTemplate))});
  }
  download({format:'zm4-research-queue-v1',clientVersion:5950,matchWeights:matchWeights(),orderPolicy:'selected_candidates',runtimeValidated:false,samples},'zm4_research_selected_compare.json');
  say(`已导出 ${rows.length} 个打法的同种子对比录像，共 ${samples.length} 段（每个打法的[原属性]/[自身属性]共用同一来源种子）。在游戏主城导入该文件，开启回放连测，跑完后导出批量结果。`);
 });
 function fillAbsoluteValues(response,description){const a=sums(response.report.sceneInfo.playerInfos[0].p1);for(const[k,,scale]of tuneFields)$('absolute_'+k).value=Number((a[k]*scale).toFixed(8));$('absoluteInfo').textContent=description+'。修改后点击应用目标属性；输入本身不会更改草稿。'}
 function fillAbsoluteDefaults(){if(!current)return;try{if(ownTemplate){fillAbsoluteValues(adjustedOwn(current,deltaValues()),'默认值：自身快照＋上方增减');return}}catch(e){fillAbsoluteValues(current,'未能使用快照＋增减（'+e.message+'），改为当前草稿');return}fillAbsoluteValues(current,'默认值：当前草稿（未导入自身快照）')}
 function deltaValues(){return Object.fromEntries(tuneFields.map(([k,label,scale])=>{const raw=$('delta_'+k).value;need(raw.trim()!=='',label+'增减不能为空');const v=Number(raw);need(Number.isFinite(v),label+'增减必须为有限数字');return [k,v/scale]}))}
 function adjustedOwn(source,deltas){need(ownTemplate,'请先导入自己的完整快照');const n=applyOwn(source,ownTemplate),p=n.report.sceneInfo.playerInfos[0].p1;
  for(const[k,label]of tuneFields){const base=Number(ownTemplate.p1[k]??0),v=base+Number(deltas[k]??0);need(Number.isFinite(base)&&Number.isFinite(v)&&v>=0,label+'调整后基础值不能为负数或非有限数字');p[k]=v}
  return validate(n)}
 function deltaLabel(d){const changed=tuneFields.filter(([k])=>d[k]!==0);return changed.length?changed.map(([k,label,scale])=>label+(d[k]>=0?'+':'')+Number((d[k]*scale).toFixed(6))+(scale===100?'个百分点':'')).join('，'):'自身原属性'}
 for(const[k,label,scale]of tuneFields){const l=document.createElement('label');l.textContent=label+'增减'+(scale===100?'（百分点）':' ');const i=document.createElement('input');i.type='number';i.step='any';i.value='0';i.id='delta_'+k;l.append(i);$('deltaFields').append(l);const o=document.createElement('option');o.value=k;o.textContent=label+(scale===100?'（百分点）':'');$('sweepField').append(o)}
 for(const[k,label,scale]of tuneFields){const l=document.createElement('label');l.textContent=label+'目标'+(scale===100?'（%）':' ');const i=document.createElement('input');i.id='absolute_'+k;i.type='number';i.step='any';i.min='0';l.append(i);$('absoluteFields').append(l)}
 $('fillAbsolute').onclick=guarded(()=>{need(ownTemplate,'请先导入自身快照，或选择用当前草稿填入');fillAbsoluteValues(adjustedOwn(apply(),deltaValues()),'已填入自身快照＋上方增减')});
 $('fillCurrentAbsolute').onclick=guarded(()=>fillAbsoluteValues(apply(),'已填入当前草稿'));
 $('applyAbsolute').onclick=guarded(()=>{const source=clone(apply()),p=source.report.sceneInfo.playerInfos[0].p1,before=sums(p),targets={};for(const[k,label,scale]of tuneFields){const raw=$('absolute_'+k).value,target=Number(raw)/scale;need(raw.trim()!==''&&Number.isFinite(target)&&target>=0,label+'目标必须是非负有限数字');const base=Number(p[k]??0),contribution=before[k]-base,value=target-contribution;need(Number.isFinite(value)&&value>=-1e-8,label+'目标低于现有装备等贡献（'+Number((contribution*scale).toFixed(4))+(scale===100?'%':'')+'），无法仅修改基础字段达到目标');p[k]=Math.max(0,value);targets[k]=target}validate(source);current=source;render();fillAbsoluteValues(current,'已应用独立目标值，上方增减未再次叠加');$('tuningInfo').textContent='当前草稿使用独立目标属性。请用顶部导出客户端回放JSON；阶梯队列仍使用自身快照＋增减。';say('已应用独立目标属性，可导出单份回放；尚未客户端运行验证。')});
 $('clearDeltas').onclick=()=>{for(const[k]of tuneFields)$('delta_'+k).value='0';say('增减已归零；当前草稿未改变，点击应用后生效。')};
 $('applyDeltas').onclick=guarded(()=>{const d=deltaValues();current=adjustedOwn(apply(),d);render();$('tuningInfo').textContent='当前草稿：'+deltaLabel(d)+'。可用顶部按钮导出单份回放JSON。';say('已按原始自身快照应用增减，尚未运行；重复应用不会叠加增减。')});
 $('exportSweep').onclick=guarded(()=>{const source=clone(apply()),d=deltaValues(),key=$('sweepField').value,field=tuneFields.find(f=>f[0]===key);need(field,'未知阶梯属性');const start=Number($('sweepStart').value),step=Number($('sweepStep').value),count=Number($('sweepCount').value);need($('sweepStart').value.trim()!==''&&$('sweepStep').value.trim()!==''&&Number.isFinite(start)&&Number.isFinite(step),'阶梯起始值与步长须为有限数字');need(Number.isInteger(count)&&count>=1&&count<=100,'阶梯组数须为1—100整数');const samples=[];for(let i=0;i<count;i++){const delta={...d,[key]:(start+step*i)/field[2]},label=(i+1)+'. '+deltaLabel(delta);samples.push({label,metadata:{attributeDeltas:delta,basis:'own_snapshot',runtimeValidated:false},response:draftResponse(adjustedOwn(source,delta))})}download({format:'zm4-research-queue-v1',clientVersion:5950,experiment:'attribute_sweep',runtimeValidated:false,samples},'zm4_attribute_sweep.json');$('tuningInfo').textContent='已导出'+count+'组：'+field[1]+'从'+start+'开始，每组增加'+step+'。请导入游戏研究室连测，再导出结果。';say('属性试验队列已导出，胜负需要客户端实际运行后确定。')});
 document.querySelectorAll('[data-page]').forEach(button=>button.onclick=()=>{for(const id of['work','batch','tuning','advanced','results'])$(id).hidden=id!==button.dataset.page;document.querySelectorAll('[data-page]').forEach(b=>b.classList.toggle('active',b===button))});
})();
