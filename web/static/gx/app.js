// SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
import {h,$,api,avatar,brand,button,facts,field,icon,modal,notify,clearNotice,roles,stamp,titleOf,checkReason} from "./ui.js";
import {isLate,transferLabel,columns,listing,header,overview,historyItems,form,decoded} from "./inquiry.js";

import {evidence,evidenceForm,revealLetter} from "./evidence.js";

import {locate,requestExtraction} from "./extract.js";
import {reviewForm,reviewData,markAll} from "./verify.js";
import {compare,standard,shown,buyForm,weightNote} from "./comparison.js";
import * as office from "./office.js";
import * as prepare from "./prepare.js";
import * as updates from "./updates.js";
import * as desk from "./desk.js";
import * as cooperation from "./coordination.js";
import * as pricing from "./pricing.js";
import * as incoming from "./intake.js";
import * as work from "./work.js";
import * as decisions from "./decisions.js";
import {reviewHistory} from "./handoff.js";
const initial=()=>({me:null,q:null,rows:[],docs:[],events:[],term:"",scope:"all",tab:"summary"});
const s=initial();
work.bind(s,desk.resizeTray,fail);
let staged,epoch=0,follow;
const idFromPath=()=>location.pathname.split("/")[2]||"";
const sections=()=>[["summary","询价概览"],["sources","客户原件"],...(s.catalog.topics.compare?[["compare","采购比选"],["drafts","内部草稿"]]:[]),["history","责任履历"]];

function loading(active){
  const question=$("#ask textarea");
  if(question)question.readOnly=active;
  for(const el of [$("#app"),$("#copilot")]){
    el.inert=active;el.setAttribute("aria-busy",String(active));
  }
}
function signIn() {
  updates.close();
  clearNotice();
  clearTimeout(follow);
  decisions.stop();
  work.close();
  incoming.stop();
  epoch++;
  loading(false);
  for(const key of Object.keys(s))delete s[key];
  Object.assign(s,initial());desk.tray(s);
  staged=null;
  $("#sheet").close();
  $("#sheet").replaceChildren();
  $("#app").innerHTML=h`<div class="login"><section class="intro">${brand()}
    <div><div class="tag">上海 · 空运出口</div><h1>从客户的第一封询价，<br>到有据可查的报价草稿。</h1>
      <svg aria-hidden="true" viewBox="0 0 460 118" fill="none">
        <path d="M16 94Q205 -48 438 84" stroke="#9cd5bd" stroke-dasharray="6 6" stroke-width="1.4"/>
        <path d="M201 20l31 6-23 14 1-11z" fill="#c9ef8c" transform="rotate(-9 212 25)"/>
        <g fill="#c9ef8c"><circle cx="16" cy="94" r="5"/><circle cx="438" cy="84" r="5"/></g>
        <g fill="#e1f1ed" font-size="15" font-weight="600"><text y="115" x="4">PVG</text><text x="420" y="106">FRA</text></g>
      </svg>
    </div><p>上海浦东　→　法兰克福　 /　机场到机场</p></section>
    <section class="signin"><form id="login"><h1>登录工作区</h1><p>使用本次演练生成的账号和口令。</p>
      ${field("账号","username","","text",h`autocapitalize="off" autocomplete="username"`)}
      ${field("口令","password","","password",h`autocomplete="current-password"`)}
      <button class="primary">进入港序 ${icon("chevron")}</button><div class="error" role="alert"></div>
      <small>仅限本机虚构材料 · 无真实外发</small></form></section>
  </div>`;
}
function invitations(){
  const extra=s.tasks?.filter(t=>t.inquiry!==s.q?.id||t.kind==="draft_review"||
    t.kind==="help"&&s.tab!=="compare"&&t.pending_id===s.me.id);
  if(extra?.length)return h`<nav class="decision-nav" aria-label="我的办理">${decisions.taskLinks(extra,s.me.id)}</nav>`;
  if(!s.q&&s.tasks&&s.me.role==="buy")return h`<div class="case-step"><div><h2>暂无待接的采购工作</h2>
    <p>核价和选稿邀请到达后会在这里显示。下方是可查阅的询价。</p></div></div>`;
}

function page(){
  const {q,me}=s;
  if(me.role==="finance") return h`<section class="panel empty">该账号没有本次询价的查看权限。</section>`;
  if(!q) return listing(s);
  if(s.missed===s.tab){
    const source=s.tab==="sources";
    return h`${header(s,sections())}<section class="panel empty" role="alert">
      <h2>${source?"指定原件已变化或不可见":"指定稿件已变化或不可见"}</h2>
      <p>请从本票当前可查的记录中重新核对。</p>
      ${button(source?"查看可用原件":"查看可用稿件","tab","primary",s.tab)}</section>`;
  }
  const assist=prepare.panel(s);
  const handoffFirst=s.tab==="compare";
  const content=s.tab==="drafts"?pricing.drafts(s):s.tab==="compare"?h`${cooperation.handoff(s)}${handoffFirst?assist:null}${compare(s,s.compare)}`:s.tab==="sources"?evidence(s):s.tab==="history"?h`${reviewHistory(s)}<section class="panel space"><h2>变更记录</h2>${historyItems(s.events,true,s.docs)}</section>`:overview(s);
  return h`${header(s,sections())}${handoffFirst?null:assist}${office.context(s)}${desk.writing(s)}${content}`;
}
function render(){
  work.close();
  const {me,q}=s;
  document.title=(q?q.reference:"客户询价")+" · 港序";
  $("#app").innerHTML=h`<div class="workspace"><aside class="rail">${brand()}${updates.badge()}
     <div class="rail-menu"><small>业务协同</small>${me.decisions?h`<a class="in-nav" href="/decisions/">${icon("stack")} 我的工作</a>`:null}${me.inbox?h`<a class="in-nav" href="/inbox/">${icon("stack")} 主动收件</a>`:null}${button("客户询价","list","selected","","mail")}
     ${me.actions.includes("team.suspend")?button("离岗与替补","op","","team.suspend","people"):null}</div>
     <div class="profile">${avatar(me.name)}<div><b>${me.name}</b><small>${roles[me.role]}<span class="profile-team"> · ${me.team}</span></small></div>
     <button type="button" class="icon-button" data-act="logout" title="退出登录" aria-label="退出登录">${icon("exit")}</button></div>
    </aside>
    <div class="surface"><div class="top"><div><span>${me.team==="SHA-A"?"澄原货运":"旁观组"}</span><span class="dot">/</span>${q?q.reference:"客户询价"}</div>
    <div><span class="flag ghost">隔离演练</span><span class="top-clock">${stamp(me.at,true)} 上海</span>
    ${work.launcher(s)}${desk.launcher(s)}<button class="icon-button" type="button" data-act="refresh" aria-label="刷新">${icon("sync")}</button></div></div>
    <main id="work" data-inquiry="${q?.id}" data-version="${q?.version}">${me.inbox?h`<a class="in-link" href="/inbox/${q&&s.intake_id?s.intake_id:""}">${icon("back",15)} ${q&&s.intake_id?"查看收件与人工核对":"返回主动收件"}</a>`:null}<div data-live-tasks aria-live="polite">${invitations()}</div><span data-live-note role="status"></span>${page()}</main></div></div>`;
  desk.tray(s);
  prepare.mount(s,usePreparation);
  if(s.tab==="sources")revealLetter();
  clearTimeout(follow);
  if(s.tasks||(me.role==="duty"&&q&&s.intake_id))follow=setTimeout(watch,3200);
}

window.addEventListener("resize",()=>{if(s.tab==="sources")revealLetter();});

function changes(data){
  const deadlines=data.q&&[isLate(data.q,data.me),data.help?.some(r=>["offered","accepted"].includes(r.state)&&Date.parse(r.due_at)<=Date.parse(data.me.at))];
  return JSON.stringify([deadlines,data.q?.version,data.cover,data.method,data.me.decisions,data.review_state,data.help?.[0],
    data.drafts?.map(d=>[d.id,d.current,d.selected]),data.coverage,data.supplements?.map(c=>[c.sha,c.matches]),data.candidates?.map(c=>[c.sha,c.required]),data.q?.holds,data.rates?.map(r=>[r.link,r.checked,r.eligible,r.binding])]);
}

// Keep the user's open record and receipt, but no longer present them as current instructions.
function markPreviousStep(){
  const card=$("#work .case-scope");
  if(!card||card.dataset.previous)return;
  card.dataset.previous="true";
  card.closest(".case-step").setAttribute("aria-label","上次查看的进度");
  $(".case-label",card).textContent="上次查看 · "+stamp(s.me.at,true)+" 上海";
  $("h2",card).prepend("当时的进度 · ");
  const receipt=$("#notice.result");
  if(receipt)receipt.prepend("上次办理 · ");
}

// Background reads never submit, navigate or restore a workspace over the user's input.
async function watch(){
  const token=epoch,root=$("[data-live-tasks]");
  const active=()=>root?.isConnected&&epoch===token;
  const idle=()=>!document.hidden&&!$("#sheet[open]")&&!work.open()&&!s.dirty&&!s.unsent&&
    !s.question?.text&&!$(".writing,main details[open]")&&!document.activeElement?.closest("input,textarea,select");
  try{
    if(!active()||document.hidden)return;
    const data=await api("page",s.q?{inquiry:s.q.id}:{});
    if(!active())return;
    if(data.me.id!==s.me.id||data.me.role!==s.me.role||Boolean(data.tasks)!==Boolean(s.tasks)||s.q&&!data.q)return window.location.reload();
    if(JSON.stringify(s.tasks)!==JSON.stringify(data.tasks)){
      s.tasks=data.tasks;
      root.innerHTML=invitations()||"";
    }
    if(!s.q&&idle()&&(JSON.stringify(data.rows)!==JSON.stringify(s.rows)||s.rows.some(q=>isLate(q,s.me)!==isLate(q,data.me)))){
      Object.assign(s,data);
      render();
      return;
    }
    const changed=s.q&&changes(data)!==changes(s);
    const note=$("[data-live-note]");
    if(!changed){note.textContent="";return;}
    // A new customer letter or expiry may invalidate the selected draft while it is open.
    const readingDraft=s.tab==="drafts";
    if(!idle()||(!readingDraft&&(!["summary","compare"].includes(s.tab)||s.viewChanged))){
      markPreviousStep();
      note.innerHTML=h`<span class="handoff-warning">${isLate(data.q,data.me)?(data.q.replied_at?"承诺反馈":"首次回复")+"已超时，"+data.q.owner+" 请立即跟进。":""}本票进度已变化，以下保留上次查看的内容。${button("核对最新进度","refresh","text")}</span>`;
      return;
    }
    clearNotice();
    // Keep the selected rate, displayed version and current tab. Only replace an idle page.
    const was=readingDraft&&(s.drafts.find(d=>d.id===s.draft)||s.drafts[0]);
    const focused=readingDraft&&document.activeElement?.closest(".draft-row")?.dataset.id;
    Object.assign(s,data);
    if(was&&data.drafts.some(d=>d.id===was.id))s.draft=was.id;
    render();
    if(focused)Array.from(document.querySelectorAll(".draft-row")).find(b=>b.dataset.id===focused)?.focus({preventScroll:true});
  }catch(e){
    if(!active())return;
    if([401,403].includes(e.status))return fail(e);
    $("[data-live-note]").textContent="未能核对最新进度，当前显示上次结果。请刷新。";
  }finally{
    if(active())follow=setTimeout(watch,3200);
  }
}
// Reloading a ticket and resuming a desk replace the same state. Only the newest read may win.
async function snapshot(request,onFailure){
  const mine=++epoch;
  loading(true);
  try{
    const data=await request();
    if(mine===epoch)return data;
  }catch(e){
    if(mine!==epoch)return;
    onFailure?.();
    throw e;
  }finally{
    if(mine===epoch)loading(false);
  }
}
// Resolve a deliberate click against the new authorized page, after restoring the desk.
function reference(tab,id){
  const item=tab==="drafts"?s.drafts.find(d=>d.id===id):
    s.pendingSource?.id===id?s.pendingSource:s.docs.find(d=>d.id===id);
  if(!item)return null;
  return JSON.stringify([s.me.team,s.me.id,s.me.role,s.q.id,item.id,item.version,
    item.sha||item.fragment?.sha,item.sequence]);
}
async function refresh(target){
  clearNotice();
  decisions.stop();
  if(location.pathname==="/"||location.pathname.startsWith("/inbox")||location.pathname.startsWith("/decisions")){
    const me=await api("me");
    updates.listen(me,fail);
    if(location.pathname.startsWith("/decisions")||(location.pathname==="/"&&me.decisions)){
      incoming.stop();work.close();s.me=me;
      return decisions.open(me, fail);
    }
    if(me.inbox){
      if(location.pathname==="/")history.replaceState({},"","/inbox/");
      s.me=me;
      return incoming.open(me,fail);
    }
    if(location.pathname.startsWith("/inbox"))history.replaceState({},"","/inquiries/");
  }
  incoming.stop();
  const id=idFromPath();
  const data=await snapshot(()=>api("page",id?{inquiry:id}:{}),()=>{
    if(s.me)history.replaceState({},"","/inquiries/"+(s.q?.id||"")+(s.q?"#"+s.tab:""));
  });
  if(!data)return;
  const {q}=data;
  updates.listen(data.me,fail);
  const fresh=s.q?.id!==q?.id||s.me?.id!==data.me.id||s.me?.role!==data.me.role||s.desk?.revision!==data.desk?.revision;
  const basisChanged=s.desk?.basis!==data.desk?.basis;
  Object.assign(s,data);
  desk.openDesk(s,fresh,basisChanged);
  if(!s.compare)s.compare={...standard};
  const offers=shown(s,s.compare);
  if(!offers.some(x=>x.link===s.rate))s.rate=offers[0]?.link;
  if(id&&!q) { history.replaceState({},"","/inquiries/"); notify("没有可访问的记录。"); }

  s.tab=sections().find(([k])=>k===location.hash.slice(1))?.[0]||"summary";
  s.missed=null;
  if(q&&target?.tab===s.tab){
    s.viewChanged=true;
    if(!target.ref||target.ref!==reference(s.tab,target.id))s.missed=s.tab;
    else if(s.tab==="sources")s.selectedDoc=target.id;
    else s.draft=target.id;
  }
  render();
}
async function go(id="",tab="summary",replace=false,focus=null){
  const target=focus?{tab,id:focus,ref:reference(tab,focus)}:null;
  history[replace?"replaceState":"pushState"]({},"","/inquiries/"+id+(id&&tab!=="summary"?"#"+tab:""));
  await refresh(target);
  window.scrollTo(0,0);
}
function fail(e,name) {
  if(e.status===401||(e.status===403&&s.me)) { signIn(); notify(e.message); return; }
  const stale=e.status===409&&name==="draft.save"&&s.q;
  const out=$("#sheet[open] .error")||$("#login .error")||(stale&&$(".writing .error"));
  if(!out)return notify(e.message);
  out.textContent=e.message;
  if(stale)out.insertAdjacentHTML("beforeend",h`<p>本次未保存，原输入可保留对照。<a target="_blank" rel="noopener" href="/inquiries/${s.q.id}#compare">在新页核对最新内容</a></p>`);
  out.scrollIntoView({block:"nearest"});
}
function readable(value){
  if(value==null||value==="")return "—";
  if(typeof value==="boolean")return value?"是":"否";
  if(Array.isArray(value))return value.map(readable).join("、")||"无";
  if(typeof value==="object")return Object.entries(value).map(([k,v])=>(columns[k]||k)+" "+readable(v)).join(" · ")||"无";
  if(typeof value==="string"&&/^\d{4}-\d\d-\d\dT/.test(value))return value.slice(0,16).replace("T"," ");
  const names={inquire:"询价",amend:"补正",client:"客户来件",supplier:"供应商资料",reply:"历史回复",auto:"自动回执",forward:"转发"};
  if(value==="clarify"||value==="no_transfer"||value==="prefer_direct")return transferLabel(value);
  if(Object.hasOwn(columns,value))return columns[value];
  if(Object.hasOwn(names,value))return names[value];
  return String(value);
}
// The signed preview remains intact. Show business consequences before lookup keys.
const lookupKeys=new Set(["jobs","waiting_help","draft_reviews","id","inquiry","sha","binding","document","link","requirement",
  "help","version","agreement","reply_revision","prior_version","message_id"]);
const purposes={
  "party.confirm":"请对照发件邮箱、联系人授权和有效付款依据。只确认联系人权限和付款方，付款条件另核。不会收款或回复客户。",
  "inquiry.verify":"按本次勾选更新运输要求。未核实的内容不能用于核价。",
  "mail.link":"把这份原件关联到本票。请核对关联对象和影响，确认后仍需核实实际内容。",
  "buy.check":"核对本方案的适用条件和采购成本。确认后只记录这份核价，尚未选用。",
};
function impactDetails(name,impact){
  const main=[],records=[];
  const same=s.q&&[impact.inquiry,impact.id].includes(s.q.id);
  if(same&&!impact.reference)main.push(["客户参考",s.q.reference]);
  const doc=same&&impact.sha&&s.docs.find(x=>x.sha===impact.sha&&x.filename===impact.filename);
  for(const [key,value] of Object.entries(impact)){
    if(key.endsWith("_id")||key==="billing"&&name==="buy.check")continue;
    if(key==="issues"&&Array.isArray(value)&&!value.length)continue;
    if(name==="draft.save"){
      if(key==="valid_before"){main.push(["本稿拟有效至（上海）",readable(value)+" 前"]);continue;}
      if(key==="pending"){main.push(["待核实",readable(value)]);continue;}
      if(key==="prior_sale"&&value==null)continue;
      if(key==="delta"){
        if(Object.keys(value||{}).length)main.push(["较上版变化",pricing.changes(value)]);
        continue;
      }
      if(key==="customer_text")continue;
    }
    if(name==="inquiry.verify"){
      if(key==="adopted"||key==="accept"&&impact.adopted||key==="excerpt"&&impact.adopted?.preference===value)continue;
      if(["reject","accept","patch","before","missing","resolution","transfer_policy"].includes(key)&&
        (!value||typeof value==="object"&&!Object.keys(value).length))continue;
      if(key==="excerpt"){main.push(["客户原话",value]);continue;}
    }
    if(name==="party.confirm"&&key==="agreement"&&value){
      main.push(["付款约定","第 "+value+" 版"]);continue;
    }
    const title=name==="party.confirm"&&key==="basis"?"付款依据":columns[key]||key;
    if(key==="transfer_sources"&&Array.isArray(value)){
      for(const proof of value)main.push(["补证结论",proof.verdict]);
      if(value.length)records.push([title,readable(value)]);
      continue;
    }
    if(key==="filename"&&doc)main.push(["对应来件",doc.subject]);
    if(lookupKeys.has(key)||key.endsWith("_version")||key==="basis"&&name==="buy.check"||key==="filename"&&doc){
      records.push([title,readable(value)]);
      continue;
    }
    if(["customer","payer"].includes(key)&&same&&value===s.q.customer_code)main.push([title,s.q.customer+" · "+value]);
    else main.push([title,readable(value)]);
  }
  return h`${purposes[name]?h`<p class="preview-purpose">${purposes[name]}</p>`:null}
    ${name==="buy.check"?weightNote(impact.billing):null}
    ${name==="inquiry.verify"&&impact.adopted?h`<section class="adopted"><b>核实并采用 · ${doc?.subject||impact.filename}</b>
      ${facts(Object.entries(impact.adopted).map(([k,v])=>[columns[k],readable(v)]))}</section>`:null}
    ${facts(main)}
    ${name==="draft.save"&&impact.customer_text?h`<b>客户版校对 · 这里只存内部稿，不发给客户</b>
      <pre class="wrap quotation-preview">${impact.customer_text}</pre>`:null}
    ${records.length?h`<details class="review-record"><summary>查看原件标识与版本</summary>${facts(records)}</details>`:null}`;
}
async function usePreparation(run){
  const result=run.result;
  if(result.kind==="filter"){
    if(s.dirty||s.unsent)return notify("请先同步本人的修改。");
    const selected=s.rates.filter(r=>result.links.includes(r.link));
    if(selected.length!==result.links.length)return notify("回价已变，刷新后重新核对。");
    s.compare={...standard,temporary:true,title:"按你的要求查看",members:selected.map(r=>r.code)};
    s.tab="compare";s.rate=selected[0].link;s.viewChanged=true;
    history.replaceState({},"","/inquiries/"+s.q.id+"#compare");
    render();
    const visible=Array.from(document.querySelectorAll(".offer[data-act=rate]")).map(b=>b.dataset.id);
    if(visible.length!==selected.length||visible.some(v=>!result.links.includes(v)))return notify("未能验证筛选结果，请还原标准比选。");
    $(".compare")?.scrollIntoView({block:"nearest"});
    return notify("已筛选 "+selected.map(r=>r.code).join("、")+"，未限制核价范围。");
  }
  if(result.action==="buy.method")return preview(result.action,result.data,null,{preparation:run.id});
  return onClick.help(s.can_request?"request":"return",null,run);
}

async function preview(name,data,back=null,origin=prepare.binding(s,name,data,back)){
  const p=await api("actions/"+name+"/preview",{data,...origin});
  staged={name,body:{key:crypto.randomUUID(),data,...origin,ticket:p.ticket},impact:p.impact,back};
  modal("核对 · "+p.title,h`<p class="hint">${p.rule}</p>
    ${name==="mail.link"&&p.impact.category==="supplier"?h`<p class="preview-purpose">关联后，本机构获准查看本票成本的销售、采购和主管可查阅、下载这封原件。不会发给客户或供应商。</p>`:null}
    ${name==="mail.link"?cooperation.proofPreview(s,data.filename):null}
    ${["cover.offer","cover.handle","buy.recall"].includes(name)?office.preview(name,p.impact):["buy.request","buy.respond"].includes(name)?cooperation.preview(p,s):name==="buy.method"?h`<p>${p.impact.hit}</p><p>${p.impact.miss}</p><p>${p.impact.effect}</p>`:impactDetails(name,p.impact)}
    ${data.reason?h`<p>办理原因 · ${data.reason}</p>`:null}
    <footer>${button("返回修改","amend")}${button("确认办理","commit","primary","","check")}</footer>`);
}
// State comes from the refreshed record. A successful request is only one step.
function feedback(name,data,impact){
  if(data.transfer_policy==="clarify")return "已记录原话，待客户澄清";
  const task=s.help?.[0], c=s.coverage;
  const count=c?.total?"已核 "+c.done+"/"+c.total:"";
  if(name==="cover.offer")return "已请"+impact.to+"代办，等对方接手。客户仍由"+impact.contact_owner+"负责";
  if(name==="cover.handle")return data.decision==="ask"?"已提请"+impact.to+"核价，客户仍由"+impact.contact_owner+"负责":impact.effect+" · 客户由"+impact.contact_owner+"继续跟进";
  if(name==="buy.recall")return "已收回核价，未正式交回。由"+impact.contact_owner+"重新安排";
  if(name==="buy.method")return data.choice==="stop"?"已停用个人建议":"个人建议已保存，未代你交办";
  if(name==="buy.request"){
    return task?.state==="offered"&&task.pending===impact.to?"已邀请，等"+task.pending+"接手核价":"已提交核价邀请，请看最新进度";
  }
  if(name==="buy.respond"){
    if(data.decision==="accept")return "已接手核价"+(count?"，"+count:"")+"，尚未交回";
    if(data.decision==="return")return "已交回核价结果，由"+impact.contact_owner+"跟进";
    return "已退回核价请求，未交回结果";
  }
  if(name==="buy.check")return (impact.code||"本份")+" 已核实"+(count?" · "+count+(c.complete?"，待交回":"，尚未交齐"):"");
  if(name==="mail.link"){
    if(!c)return "已关联原件，请核对适用范围";
    if(!c.total)return "已关联原件，核价范围待核对";
    return "已关联原件 · 费用"+count+(c.complete?"，待交回":c.done?"，请核对剩余项":"，尚未核价");
  }
  if(name==="party.confirm")return "已核实身份与付款方，付款条件另核";
  if(name==="inquiry.verify")return "已记录本次核对"+(s.q?.missing.length?"，还需核对 "+s.q.missing.length+" 项":"");
  if(name==="draft.save")return "内部稿已保存，未发送";
  if(name==="buy.select")return "已内部选用，未对客报价或订舱";
  return "已记录"+(titleOf[name]||"本次办理");
}
async function commit(){
  const {name,body,impact}=staged;
  const actor=s.me.id, current=staged;
  const result=await api("actions/"+name+"/commit",body);
  if(staged!==current||s.me?.id!==actor)return;
  if(name==="draft.save"){s.working=null;s.dirty=false;}
  if(result.kind==="link") s.selectedDoc=result.object;
  const uid=result.kind==="inquiry"&&name!=="team.suspend"?result.object:idFromPath();
  if(name==="draft.save")s.draft=result.object;
  await go(uid,name==="draft.save"?"drafts":uid===s.q?.id?s.tab:"summary",true);
  if(staged!==current||s.me?.id!==actor)return;
  staged=null;
  $("#sheet").close();
  const outcome=feedback(name,body.data,impact);
  if(name==="draft.save"){
    // Multiple versions may share a code. A save receipt belongs to the exact draft displayed.
    const note=$(".draft-receipt"), saved=s.drafts?.find(d=>d.id===result.object);
    if(saved&&note?.dataset.draftId===saved.id){
      note.textContent=saved.code+" 第 "+saved.sequence+" 版 · "+outcome+" · 回执 "+result.receipt.slice(0,8);
      return;
    }
  }
  notify(outcome,result.receipt);
}
const onClick={
  ...desk.handlers(s,render,go,fail,snapshot),
  logout:async()=>{await api("logout");history.replaceState({},"","/");signIn();},
  list:()=>go(),open:id=>go(id),tab:t=>go(s.q.id,t),refresh,close:()=>$("#sheet").close(),
  filter:scope=>{s.scope=scope;render();},
  locate:i=>locate(s,i),extract:link=>requestExtraction(s,link,render),
  sort:key=>{s.compare={...s.compare,sort:key};s.viewChanged=true;render();},rate:id=>{s.rate=id;s.viewChanged=true;render();},
  candidate:filename=>cooperation.candidate(s,filename),
  "rate-jump":key=>{
    const target=$(key==="link"?'.batch .batch-rate:not(.supplement) button.primary':'.help-row [data-act="help"][data-id="return"]');
    if(!target)return notify("当前进度已有变化，请重新核对。");
    target.focus({preventScroll:true});
    target.scrollIntoView({block:"center"});
  },
  "expand-reason":(_,button)=>{
    const input=button.parentElement.querySelector('input[name="reason"]');
    const expanded=document.createElement("textarea");
    expanded.name=input.name;expanded.required=input.required;
    expanded.setAttribute("aria-describedby",input.getAttribute("aria-describedby"));
    expanded.value=input.value;expanded.rows=5;
    button.parentElement.querySelector(".reason-preview")?.remove();
    input.replaceWith(expanded);button.remove();
    expanded.style.height=expanded.scrollHeight+2+"px";
    expanded.setSelectionRange(0,0);expanded.focus();expanded.scrollTop=0;
  },
  "inspect-rate":link=>{
    s.rate=link;
    if(!shown(s,s.compare).some(r=>r.link===link))s.compare={...standard};
    render();
    const panel=$('[data-panel="costs"]');
    panel?.querySelector('[data-act="draft-open"]')?.focus({preventScroll:true});
    panel?.scrollIntoView({block:"center"});
  },
  office:name=>office.form(s,name),
  help:async (step,_,run)=>{
    const owner=s.me.id, uid=s.q.id, item=s.help[0], page=epoch;
    const data=await api("page",{inquiry:uid});
    if(page!==epoch||s.me?.id!==owner||s.q?.id!==uid)return;
    if(!data.q||data.me.id!==owner||data.me.role!==s.me.role)return window.location.reload();
    if(changes(data)!==changes(s)||s.q.owner_id!==data.q.owner_id){
      if(!s.dirty&&!s.unsent){Object.assign(s,data);render();}
      return notify("本票已有变化，请核对最新接收人和依据后再办理。");
    }
    if(step!=="request"&&!item)return;
    cooperation.form(s,step,run);
  },chain:id=>cooperation.trace(s,id),
  "see-draft":id=>{if($("#sheet").open)$("#sheet").close();return go(s.q.id,"drafts",false,id);},
  proof:id=>{$("#sheet").close();return onClick["source-go"](id);},
  buy:name=>modal(titleOf[name],buyForm(s,name)),
  "verify-form":id=>reviewForm(s,id),"accept-all":markAll,
  "verify-group":id=>reviewForm(s,id,s.unverified[id]),
  draft:id=>{s.draft=id;s.viewChanged=true;render();},
  "draft-open":id=>modal("起草报价",pricing.editor(s,id)),
  "draft-trail":async id=>pricing.trail((await api("events",{kind:"draft",object:id})).events),
  choose:id=>modal("选用此稿",pricing.choose(s,id)),
  "party-confirm":()=>preview("party.confirm",{inquiry:s.q.id,link:s.party.link,reason:"核对客户来件、联系人权限与本次付款依据"}),
  "evidence-form":op=>modal(titleOf[op],evidenceForm(s,op)),
  "source-go":id=>go(s.q.id,"sources",false,id),
  "select-doc":id=>{s.selectedDoc=id;s.viewChanged=true;render();$(".doc-nav .chosen")?.focus({preventScroll:true});},
  op:key=>modal(titleOf[key],form(s,key)),commit,
  amend:()=>{const {name,back}=staged;staged=null;if(back){modal(titleOf[name]||"返回修改",h`<div id="restore"></div>`);$("#restore").replaceWith(back);}else $("#sheet").close();}
};
document.addEventListener("click",async e=>{
  const button=e.target.closest("button[data-act]");
  if(!button||button.disabled)return;
  button.disabled=true;
  try{
    if(s.dirty&&["list","logout","refresh"].includes(button.dataset.act))await onClick.sync();
    await onClick[button.dataset.act](button.dataset.id,button);
  }
  catch(error){fail(error,button.dataset.act==="commit"?staged?.name:null);}
  finally{button.disabled=false;}
});
document.addEventListener("submit",async e=>{
  e.preventDefault();
  const f=e.target;
  if(!checkReason(f))return;
  const submit=f.querySelector("button:not([type=button])");
  if(submit?.disabled)return;
  if(submit)submit.disabled=true;
  try{
    if(f.dataset.inbox){await incoming.submit(f,e.submitter);return;}
    if(f.id==="login"){await api("login",Object.fromEntries(new FormData(f)));await refresh();}
    else if(f.id==="work-ask")await work.ask(f);
    else if(f.id==="ask")await onClick.ask(f);
    else if(f.dataset.draft)await preview(f.dataset.draft,pricing.params(s,f),f);
    else if(f.dataset.office)await preview(...office.params(s,f),f);
    else if(f.dataset.help)await preview(...cooperation.params(s,f),f);
    else if(f.dataset.buy)await preview(f.dataset.buy,{id:s.q.id,version:s.q.version,link:f.dataset.link,reason:f.elements.reason.value},f);
    else if(f.dataset.review){
      const data=reviewData(s,f);
      if(data)await preview(f.dataset.review,data,f);
    }
    else if(f.dataset.evidence) {
      const data=Object.fromEntries(new FormData(f));
      if(data.version) data.version=Number(data.version); else data.inquiry=s.q.id;
      await preview(f.dataset.evidence,data,f);
    }
    else if(f.dataset.op) await preview(f.dataset.op,decoded(f,s.q),f);
  }catch(error){fail(error,f.dataset.draft);}
  finally{if(submit)submit.disabled=false;}
});
document.addEventListener("input",e=>{
  if(e.target.closest("form[data-review]"))$("#sheet .error").textContent="";
  if(e.target.closest("#ask"))s.unsent=e.target.value;
  if(e.target.closest(".writing")){
    s.dirty=true;s.syncNote="尚未同步";
    const f=e.target.form;
    s.working={link:f.dataset.link,...Object.fromEntries(new FormData(f))};
    document.querySelectorAll(".sync-state").forEach(t=>t.textContent=s.syncNote);
  }
  if(e.target.id==="search"){
    const old=e.target, pos=old.selectionStart;
    s.term=old.value;
    const t=document.createElement("template");
    t.innerHTML=listing(s);
    const root=$(".panel",$("#work"));
    for(const node of [...root.children].slice(1)) node.remove();
    root.append(...[...$(".panel",t.content).children].slice(1));
    old.setSelectionRange(pos,pos);
  }
});
window.addEventListener("popstate",()=>refresh().catch(fail));
window.addEventListener("pageshow",e=>{if(e.persisted)refresh().catch(fail);});
refresh().catch(e=>e.status===401?signIn():fail(e));
