// SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
import {h,icon,avatar,button,stamp,field,pick,facts,titleOf,roles} from "./ui.js";
import {returnInfo,staleHelp,customerTiming} from "./coordination.js";

export const transferLabel=policy=>({clarify:"中转限制待客户澄清",prefer_direct:"直达优先，中转仅作备选",no_transfer:"全程禁止中转"})[policy]||"中转条件待核";
export const columns = {
  follow_up:"整票交接后谁来跟进",jobs:"收件工作版本",waiting_help:"核价委托版本",draft_reviews:"送选版本",
  clarification:"待客户澄清",excerpt:"本次原话",transfer:"中转核对",transfer_sources:"补证依据",verdict:"判断",reply_revision:"补证修订",requirement:"客户要求依据",
  customer:"客户",link:"依据关联",link_version:"原件版本",agreement:"约定版本",party_version:"核实版",payer:"付款人",scope:"适用范围",until:"有效截止",roles:"授权范围",issues:"待核项",
  checks:"核实记录",missing:"未核要求",accept:"采信",reject:"拒绝",before:"原值",patch:"更正",resolution:"核实依据",response_minutes:"耗时（分钟）",replied_at:"实质回复",promise_due:"下次反馈",reply_link:"回复原件",
  rate_until:"供应商运价截止（上海）",prior_sale:"上版售价（USD）",adopted:"核实并采用",sale:"售价（USD）",profit:"预计毛利（USD）",sequence:"草稿版",customer_text:"客户版校对",delta:"较上版",draft:"选择的草稿",draft_version:"草稿变更版",
  help:"核价委托",help_version:"委托版本",chargeable:"计费重（kg）",code:"方案",supplier:"供应商",cost:"采购总成本（USD）",freight:"空运费",security:"安检费",valid_before:"接受截止前",binding:"依据指纹",check_version:"核价版本",prior_version:"原版本",
  pricing:"核价依据",resume_pricing:"核实客户恢复核价",checked_by:"核价经办人",amendment_version:"更改授权核实版",effect:"本次影响",inquiry_version:"询价版本",holds:"待核变更",filename:"文件名",inquiry:"询价",sha:"SHA-256",category:"来件类型",link_version:"关联版本",
  document:"原件编号",message_id:"消息标识",subject:"主题",active:"当前有效",sender:"发件人",root:"原始消息",
  id:"询价标识",reference:"客户参考",customer_code:"客户编号",contact:"联系人",
  route:"航线",service:"服务范围",cargo:"品名",boxes:"件数（箱）",gross_kg:"毛重（kg）",
  volume_cbm:"体积（m³）",ready_at:"货好",received_at:"收件",due_at:"最晚首次回复",preference:"客户原话",transfer_policy:"中转条件",
  source:"依据",owner:"当前负责人",pending:"待接手",next_owner:"变更后主责",from_kg:"原毛重",to_kg:"更正毛重",
  from:"停用",to:"替补",version:"当前版本",basis:"要求版",inquiries:"受影响的询价",reason:"原因"
};
const physical=q=>h`${q.boxes} 箱 · ${Number(q.gross_kg)} kg · ${Number(q.volume_cbm)} m³`;
const route=q=>h`<span class="route">${q.route.slice(0,3)} ${icon("plane",15)} ${q.route.slice(-3)}</span>`;
export const isLate=(q,me)=>customerTiming(q,me).late;
const state=(q,me)=>me.role==="buy"?(q.pending?"待交接":"对客跟进"):(q.pending?"待接手":"跟进中");
const deadline=(q,me)=>h`<span class="deadline ${isLate(q,me)?"late":""}">${icon("time",15)} ${stamp(q.promise_due||q.due_at,true)}${isLate(q,me)?" 已超时":""}</span>`;
export function listing(s) {
  const {rows,me,term,scope}=s;
  const screens=[["all","全部",()=>true],["mine","我负责对客",q=>q.owner_id===me.id],
    ...(me.role==="buy"?[]:[["pending","待我接手整票",q=>q.pending_id===me.id]]),["late","已超时",q=>isLate(q,me)]];
  const matches=rows.filter(screens.find(x=>x[0]===scope)[2]).filter(q=>[q.reference,q.customer,q.contact,
      q.customer_code,q.owner,q.route].join(" ").toLowerCase().includes(term.trim().toLowerCase()));
  return h`<section class="page-title"><div><h1>客户询价</h1><p>空运出口 <span class="dot">·</span> 机场到机场${me.role==="buy"?" · 下表列出整票的对客进度，核价和选稿看上方工作。":""}</p></div>
    ${me.actions.includes("inquiry.register")?button("登记询价","op","primary","inquiry.register","plus"):""}</section>
    <section class="panel">
      <div class="toolbar"><div class="filters">${screens.map(([k,label,fn])=>button(h`${label} <b>${rows.filter(fn).length}</b>`,"filter",k===scope?"active":"",k))}</div>
      <label class="search">${icon("search")}<input aria-label="搜索询价" placeholder="参考号、客户、负责人" value="${term}" id="search"></label></div>
      <div class="gridhead"><span>客户 / 参考号</span><span>航线与货量</span><span>回复客户 · 上海</span><span>对客负责人</span><span>状态</span></div>
      ${matches.map(q=>h`<button type="button" data-act="open" data-id="${q.id}" class="record">
        <span class="record-title"><b>${q.customer}</b><small>${q.reference} · ${q.contact}</small></span>
        <span>${route(q)}<small>${physical(q)}</small></span>
        <span>${deadline(q,me)}<small>${q.promise_due?"向客户反馈方案":"回复客户"}</small></span>
        <span class="person">${avatar(q.owner)}${q.owner}</span>
        <span class="flag ${q.pending?"amber":""}">${state(q,me)}</span>${icon("chevron")}
      </button>`)}
      ${matches.length?"":h`<div class="empty">${icon("mail",38)}<h3>${rows.length?"没有匹配的询价":"还没有询价"}</h3>
        <p>${rows.length?"试试其他筛选条件。":"新的询价和责任交接会在这里显示。"}</p></div>`}
      <footer>共 ${matches.length} 份询价 · 本机构可见 ${rows.length} 份</footer>
    </section>`;
}
function hold(s,issue){
  const {q}=s;
  const visible=issue.link&&(s.pendingSource?.id===issue.link||s.docs.some(m=>m.id===issue.link));
  const owner=q.owner_id===s.me.id;
  const job=s.help.find(r=>["offered","accepted"].includes(r.state));
  const returnFirst=job&&[job.pending_id,job.owner_id].includes(s.me.id)&&s.me.actions.includes("buy.respond")&&!owner;
  const fields=issue.fields.map(k=>columns[k]||k).join("、");
  const note=visible?"待核实 "+fields+" · "+q.owner+" 跟进":
    owner?"请核实"+fields+"，确认前沿用原登记值。":
    returnFirst?"本轮依据已变，请先在采购比选中退回本轮核价，再等"+q.owner+"核实。":
    "等待"+q.owner+"核实"+fields+"。"+(s.me.role==="buy"?"收到新邀请后再核价。":"核实后再按本票进度继续。");
  return h`<div class="hold"><div><b>客户补件 · 旧依据已暂停</b>
    <p>${note}</p>${issue.clarification?h`<p>${issue.clarification}</p>`:null}</div>
    ${visible?button("核对来件","source-go","",issue.link,"file"):
      owner&&issue.intake&&s.intake_id&&s.tab!=="summary"?h`<a href="/inbox/${s.intake_id}">核实这次来件</a>`:null}
    </div>`;
}

export function header(s,tabs) {
  const {q,me}=s, active=q.owner_id===me.id||me.role==="lead";
  return h`<div class="back">${button("全部询价","list","text","","back")}</div>
  <div class="page-title detail-title"><div><div class="heading"><h1>${q.reference}</h1>
    <span class="flag ${q.pending?"amber":""}">${state(q,me)}</span><span class="rev">v${q.version}</span></div>
    <p>${q.customer} <span class="dot">/</span> ${q.contact} <span class="dot">·</span> ${route(q)}</p></div>
    <div class="actions">${q.pending_id===me.id?[button("退回","op","","inquiry.decline"),button("确认接手","op","primary","inquiry.accept","check")]:null}
    ${active?[button("更正毛重","op","","inquiry.correct"),button("转交整票","op",s.intake_id?"":"primary","inquiry.assign","people")]:null}</div></div>
    ${q.holds.map(issue=>hold(s,issue))}
    <nav class="tabs">${tabs.map(([k,t])=>button(t,"tab",s.tab===k?"active":"",k))}</nav>`;
}
function salesStep(s){
  const {q,me,party}=s;
  if(!s.intake_id||!party||q.owner_id!==me.id||q.pending||!me.actions.includes("buy.request"))return;
  const task=s.help.find(h=>["offered","accepted"].includes(h.state));
  const customer=customerTiming(q,me,task?.due_at);
  const urgent=customer.late||customer.conflict;
  const lead=(title,note,actions)=>h`<section class="case-step ${urgent?"case-due":""}" aria-label="本票下一步">
    ${urgent?h`<div class="reply-alert" role="status">
      <div><h2>${customer.late?customer.kind+"已超时 · "+q.owner+"，请立即跟进":q.owner+"，请先核对"+customer.kind+"，不要等核价"}</h2>
      <p>${customer.late?"原定 "+customer.at:customer.kind+"截止 "+customer.at+"，核价交回 "+stamp(task.due_at,true)}（上海）。内部办理不会延长客户期限。演练中不要联系真实客户。</p></div>
      ${button("核对客户回复记录","tab","primary","sources","mail")}</div>`:null}
    <div class="case-scope"><span class="case-label">${urgent?"内部进度":"本票下一步"}</span><h2>${title}</h2><p>${note}</p></div><div class="actions">${actions}</div></section>`;
  if(q.holds.some(h=>h.intake))return lead("是否按客户的新来件变更这票询价？","先核对新旧内容。确认前，原值不变，受影响的核价和报价暂停。",
    h`<a class="review-link" href="/inbox/${s.intake_id}">核实这次来件</a>`);
  if(!party.confirmed){
    const contact=party.roles.includes("amend")?"有更改权":"更改权待核";
    const payer=party.payer===q.customer_code?q.customer+"（"+party.payer+"）":party.payer;
    return lead("客户身份和付款方都对吗？",party.issues.length?party.issues.join("、"):
      "客户资料显示，"+q.contact+" · "+(party.roles.includes("inquire")?"有询价权":"询价权待核")+" · "+contact+
      "。付款方 "+payer+"。这一步只核对身份与付款方，付款条件另核。确认后再核对运输要求。",
      party.issues.length?button("核对客户来件","tab","","sources"):button("核实客户与付款方","party-confirm","primary"));
  }
  if(q.holds.length||q.missing.length){
    if(q.transfer_policy==="clarify")return lead("中转要求还需客户确认",
      "原话「"+q.checks.preference.excerpt+"」。需要客户补充说明才能继续报价。请核实新来件，演练中不要联系真实客户。",button("查看全部依据","tab","primary","sources"));
    const groups=Object.entries(s.unverified||{}).sort((a,b)=>Number(b[1].includes("preference"))-Number(a[1].includes("preference")));
    const wording=groups.map(([id,keys],i)=>{
      const action=keys.length===1?"核实"+columns[keys[0]]:keys.includes("preference")?
        "判断中转要求并核对 "+keys.length+" 项":"核对"+keys.map(k=>columns[k].split("（")[0]).join("、");
      return button(action,"verify-group",i?"":"primary",id,"file");
    });
    const choose=q.missing.includes("preference");
    const note=choose?"客户原话「"+q.preference+"」。是优先直达、明确禁止中转，还是要再问清楚？这会影响可以比较的运价。":
      "请对照客户来信，核实件数、重量等还不能用于核价的内容。";
    return lead(choose?"客户对中转有什么要求？":"哪些运输要求可以用于核价？",
      note+(groups.length>1?" 资料来自 "+groups.length+" 份原件，请分别核对。":""),
      [...wording,button("查看全部依据","tab",groups.length?"text":"primary","sources")]);
  }
  if(task){
    if(staleHelp(s,task))return lead("核价依据已变 · 等"+(task.pending||task.owner)+"退回",
      "原委托已不能交回。退回后请按最新条件重新安排，你继续负责对客回复。",
      button("查看核价进度","tab",urgent?"":"primary","compare"));
    return lead(task.pending?"等"+task.pending+"接手核价":task.owner+"正在核价",
      (new Date(task.due_at)<=new Date(me.at)?"核价已到期，请跟进 · ":"核价交回 ")+stamp(task.due_at,true)+"。"+(task.pending?"对方接手前，请你跟进。":s.coverage?.total?"已核 "+s.coverage.done+"/"+s.coverage.total+"，尚未交回。":"")+(urgent?"":"你仍需在 "+customer.at+" 前"+customer.kind+"。"),button("查看核价进度","tab",urgent?"":"primary","compare"));
  }
  const returned=s.help[0];
  if(s.can_request&&returned?.state==="returned")return lead("核价已退回 · 请先核对退回原因",
    returned.owner+" 的退回说明 · "+returned.reason+"。"+returnInfo(returned.scope.progress)+"请先查清退回问题再交办。你仍负责客户回复。",
    [button("查看核价进度","tab","primary","compare"),button("请同事核价","help","","request","people")]);
  if(s.cover)return;
  if(s.method?.self_buy&&!s.requires_review)return lead(s.rates.some(r=>r.selected)?"已内部选用，仍由你跟进客户":"自己核价，还是请同事帮忙？",
    "你可以核对采购回价，保存内部报价稿后自己选用。请同事核价则需交另一人选稿。", [button("查看回价并自办","tab","primary","compare"),s.can_request?button("请同事核价","help","","request","people"):null]);
  if(s.can_request&&s.method?.full_price)return lead("请谁交一份完整报价？","同事须核对本票所有适用成本并制定内部售价。你负责跟进客户和安排选用。",button("委托核价与定价","help","primary","request","people"));
  if(s.can_request)return lead("请谁核对运输成本？",physical(q)+" · "+q.service+" · "+transferLabel(q.transfer_policy)+
    "。请同事核价只使用已有运价，不联系供应商。交回后由你定价并跟进客户。",button("请同事核价","help","primary","request","people"));
  if(s.review_state)return lead(s.review_log?"查看送选进度与结果":s.method?.full_price?"已交回售价，请安排内部选用":"核价已交回，可以定价了",s.review_log?"核对指定版本和交接结果，客户仍由你跟进。":s.method?.full_price?"核对受托人交回的成本、时效及内部售价。":"对照成本、时效与中转条件确定内部售价。保存草稿不会自动送选或发给客户。",h`<a class="review-link" href="/decisions/${q.id}">继续本票办理</a>`);
}

function helpTiming(s){
  const r=s.help.find(x=>["offered","accepted"].includes(x.state));
  if(!r)return [];
  return [[staleHelp(s,r)?"核价等退回":r.pending?"核价等接手":"核价负责人",r.pending||r.owner],
    ["核价交回期限",stamp(r.due_at,true)]];
}

export function overview(s){
  const {q,me}=s;
  const next=salesStep(s);
  return h`${next}<div class="split">
  <div><section class="panel space"><div class="between"><h2>运输要求</h2><span class="flag ${q.missing.length?"amber":""}">${q.holds.some(h=>h.fields.includes("pricing"))?"待核客户指令":q.missing.length?"待核 "+q.missing.length+" 项":"要求已核实"}</span></div><div class="route-card">
    <b>PVG<small>上海浦东</small></b><span>${icon("plane",22)}<small>空运出口</small></span><b>FRA<small>法兰克福</small></b>
  </div>${facts([["品名",q.cargo],["装载",physical(q)],["货好时间",stamp(q.ready_at,true)],["服务范围",q.service],
   [q.missing.includes("preference")?"原登记要求":"客户要求",q.preference],
   ...(q.transfer_policy==="clarify"?[["待澄清原话",q.checks.preference.excerpt]]:[]),
   ["中转条件",transferLabel(q.transfer_policy)]])}
   ${s.intake_id||/^[a-f0-9]{64}$/i.test(q.source)?h`<details class="review-record"><summary>查看登记来源</summary><small>原始来件 · ${q.source}</small></details>`:facts([["原始来件",q.source]])}
   ${q.transfer_policy?button("核对客户要求","source-go","text",q.checks.preference.link,"file"):null}</section>
  ${s.party?h`<section class="panel space">
    <div class="between"><h2>客户与付款方</h2><span id="identity-status" class="flag ${s.party.confirmed?"":"amber"}">${s.party.confirmed?"已核实":"待核实"}</span></div>
    ${facts([["联系人",s.party.sender?q.contact+" · "+s.party.sender:q.contact],["联系权限",!s.party.confirmed?"待核实":s.party.roles.includes("amend")?"询价与更改":"仅可询价，请核实更改授权"],["付款方",s.party.payer===q.customer_code?q.customer+" · "+s.party.payer:s.party.payer],["适用范围",s.party.scope],["付款依据",s.party.basis]])}
    ${s.party.issues.length?h`<p class="hint">${s.party.issues.join("、")}，由 ${s.party.owner} 负责。</p>${button("查看原件","tab","text","sources","file")}`:
      !next&&!s.party.confirmed&&(me.id===q.owner_id||me.role==="lead")?button("核实客户与付款方","party-confirm","primary"):null}
  </section>`:null}</div>
  <aside><section class="panel space"><h2>责任与时限</h2>
    ${facts([["对客负责人",q.owner],...(q.pending?[["整票等接手",q.pending]]:[]),...helpTiming(s),["原始收件",stamp(q.received_at,true)],["实际登记",stamp(q.registered_at,true)],
        ["首次回复期限",q.replied_at?stamp(q.due_at,true):deadline(q,me)],["客户编号",q.customer_code]])}
    ${q.response_minutes?h`<p>首次回复 ${stamp(q.replied_at)} · ${q.response_minutes.total} 分钟<br>登记前 ${q.response_minutes.before} 分钟 / 登记后 ${q.response_minutes.after} 分钟</p><b>承诺反馈　${deadline(q,me)}</b>`:null}
    ${q.pending?h`<p class="hint">${q.pending} 明确接手前，仍由 ${q.owner} 负责。</p>`:null}</section>
    <section class="panel space"><h2>最近动态</h2>${historyItems(s.events.slice(-3),false)}</section></aside>
  </div>`;
}
function historyValue(key,value){
  if(value==null)return "—";
  if(key==="transfer_policy")return transferLabel(value);
  if(key==="holds")return value.map(r=>r.filename+" · "+r.fields.map(k=>columns[k]).join("、")).join("，")||"无";
  if(key==="missing")return value.map(k=>columns[k]).join("、")||"无";
  if(key==="checks")return Object.entries(value).map(([k,v])=>
    (columns[k]||k)+" "+(v.decision==="rejected"?"拒绝":v.excerpt||v.value)+" · 原件 v"+v.link_version
  ).join("，")||"无";
  if(typeof value==="object")return JSON.stringify(value);
  return value;
}
function historyTitle(e,previous){
  if(e.action!=="intake.confirm"||e.kind!=="inquiry")return titleOf[e.action]||e.action;
  if(!e.before.id&&e.after.id)return "登记本票询价";
  const same=e.receipt&&previous?.receipt===e.receipt;
  const reused=Object.entries(e.after.checks||{}).filter(([k,v])=>
    v.purpose&&v.decision==="accepted"&&JSON.stringify(v)!==JSON.stringify(e.before.checks?.[k]));
  return (same?"同次提交 · ":"")+(reused.length?"核价可沿用 "+reused.length+" 项":"更新本票来件资料");
}
function eventSources(e,docs){
  if(e.action!=="intake.confirm")return h`<p>依据 ${e.source}</p>`;
  // Only resolve original references already visible on this inquiry.
  const ids=new Set((e.source||"").split(","));
  const items=docs.filter(d=>[d.document,d.id,d.sha].some(id=>ids.has(id)));
  return h`<div class="event-sources">
    <p>本票可查 ${items.length} 份原件</p>
    ${items.map(d=>{
      const used=Object.entries(e.after.checks||{}).filter(([k,v])=>v.document===d.document&&
        JSON.stringify(e.before.checks?.[k])!==JSON.stringify(v)).map(([k])=>columns[k]).filter(Boolean);
      return h`<div>${button((d.subject||d.filename)+" · "+stamp(d.received_at,true),"source-go","text",d.id,"file")}
        ${used.length?h`<small>这次核对 · ${used.join("、")}</small>`:null}</div>`;
    })}
    <details><summary>查看原始依据编号</summary><small>${e.source}</small></details>
  </div>`;
}
export function historyItems(events,full=true,docs=[]) {
  return h`<ol class="timeline">${[...events].reverse().map((e,i,rows)=>h`<li>
    <div class="between"><strong>${historyTitle(e,rows[i+1])}</strong><small>${stamp(e.at,true)}</small></div>
    <p>${e.actor} · ${e.reason} · v${e.version}</p>
    ${full?h`<details><summary>核对变化和回执</summary>${eventSources(e,docs)}
      ${facts(Object.entries(e.after).filter(([k,v])=>columns[k]&&k!=="id"&&JSON.stringify(v)!==JSON.stringify(e.before[k])).map(([k,v])=>[columns[k],historyValue(k,e.before[k])+" → "+historyValue(k,v)]))}
      <p>回执 ${e.receipt}</p><small>实际记录 ${e.recorded}</small></details>`:null}
  </li>`)}</ol>`;
}
export function form(s,name) {
  const {me,q}=s;
  const peers=me.members.filter(m=>["duty","sales","lead"].includes(m.role)).map(m=>[m.id,m.name+" · "+roles[m.role]]);
  const body = name==="inquiry.register"? [
    field("客户参考","reference"),field("客户编号","customer_code"),field("客户名称","customer"),field("联系人","contact"),
    field("收件时间","received_at",me.at.slice(0,16),"datetime-local"),field("最迟回复","due_at","","datetime-local"),
    field("品名（普货）","cargo"),field("件数（箱）","boxes","","number",h`min="1"`),
    field("毛重（kg）","gross_kg","","number",h`min="0.001" step="0.001"`),
    field("体积（m³）","volume_cbm","","number",h`min="0.0001" step="0.0001"`),
    field("货好时间","ready_at","","datetime-local"),field("客户要求原话","preference"),
    field("原件引用","source"),pick("派给","to",[["",me.name+" 继续负责"],...peers.filter(([id])=>id!==me.id)],"")
  ] : [name==="inquiry.assign"?pick("接手人","to",peers.filter(([id])=>id!==q.owner_id)):null,
    name==="team.suspend"?[pick("停权人员","member",peers.filter(([id])=>id!==me.id)),pick("替补","substitute",peers,me.id)]:null,
    name==="inquiry.correct"?[field("新毛重（kg）","gross_kg",Number(q.gross_kg),"number",h`min="0.001" step="0.001"`),field("依据","source")]:null,
    field("办理原因","reason")];
  return h`<form data-op="${name}"><p class="hint">${name==="inquiry.register"?"PVG → FRA · 机场到机场 · 上海时间":name==="team.suspend"?"立即停权，未清事项由替补接管。":"当前版本 v"+q.version+" · "+q.reference}</p>
    <div class="formgrid">${body}</div><footer><button class="primary">预览变化</button></footer></form>`;
}
export function decoded(el,q) {
  const fields=Object.fromEntries(new FormData(el));
  for(const key of ["to","boxes","member","substitute"]) if(key in fields) fields[key]=fields[key]?Number(fields[key]):null;
  if(el.dataset.op==="inquiry.register") {
    for(const key of ["received_at","ready_at","due_at"]) fields[key]+=":00+08:00";
    return {...fields,route:"PVG-FRA",service:"机场到机场"};
  }
  return el.dataset.op==="team.suspend"?fields:{...fields,id:q.id,version:q.version};
}
