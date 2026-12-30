// SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
import {h,avatar,brand,icon,roles,stamp,titleOf} from "./ui.js";

const statuses={queued:"等待分析",running:"正在分析",ready:"候选已就绪",manual:"请人工核对",off:"人工办理",isolated:"受限",unknown:"结果不明",stale:"迟到未采用",rejected:"未通过校验"};
const fields={gross_kg:"毛重",volume_cbm:"体积",boxes:"件数",ready_at:"货好时间",preference:"客户要求",route:"航线",service:"服务范围",cargo:"品名",origin:"起运地",destination:"目的地",due_at:"回复要求",special:"特别说明",mark:"唛头",reference:"客户参考"};
const units={gross_kg:"kg",boxes:"箱",volume_cbm:"m³"};
const kinds={finance:"受限资料核对",unmatched:"签收待归属",escalation:"分派待办"};
export const label=k=>fields[k]||k;
export const text=(k,value)=>{
  const v=String(value??"");
  if((k==="ready_at"||k==="due_at")&&/^\d{4}-\d\d-\d\dT/.test(v))return v.slice(0,16).replace("T"," ");
  return v&&units[k]?v.replace(/(\.\d*?)0+$/,"$1").replace(/\.$/,"")+" "+units[k]:v;
};
const number=i=>String(i+1).padStart(2,"0");
export const cmd=(action,title,key="",cls="",symbol="")=>h`<button type="button" data-in="${action}" data-key="${key}" class="${cls}">${symbol?icon(symbol,16):null}${title}</button>`;
const download=(doc,n=0)=>"/api/intake-original/"+doc+"/"+n;
const position=(m,k)=>m?.locations.find(l=>l.key===k)?.label||"原文";
const roleName=d=>d.reference||kinds[d.purpose]||"归属待核";

export function sourceName(d,x){
  const index=d.materials.findIndex(m=>m.document===x.document);
  return (index<0?"历史来信":number(index))+(x.source==="body"?" 正文":" 附件");
}

export function mailWarning(c){
  if(!c||c.complete)return null;
  const last=c.observed_at?"上次核对邮箱 "+stamp(c.observed_at,true)+"。":"还没有核对过邮箱。";
  const gap=c.gaps?.length?"仍有 "+c.gaps.length+" 封没有收到原件。":"可能还有新信未同步。";
  return h`<p class="in-amber">${last}${gap}这里不能判断客户是否已回复。${c.enabled?"请刷新收件记录，仍未同步时只核对演练邮箱。":"请由值班人核对演练邮箱。"}</p>`;
}

export function coverage(c){
  if(!c)return h`<div class="in-status"><span class="in-dot"></span>仅显示分配给你的受限事项</div>`;
  return h`<div class="in-status ${c.complete?"":"problem"}"><span class="in-dot"></span>
    <b>${c.complete?"已同步":c.gaps?.length?"仍有邮件未收齐":!c.enabled?"自动收件已停用":"可能还有新信未同步"}</b>${c.total==null?"暂无清单":h`<span>${c.current?"":"上次 "}${c.received} / ${c.total} 封</span>`}
    <span>${stamp(c.observed_at)}</span>${c.manual?h`<span>人工补入 ${c.manual}</span>`:null}
    ${cmd("coverage","查看收件情况","","in-small")}</div>`;
}

export function queue(s){
  const {records,me,item,filter,term}=s;
  const list=records.filter(r=>(filter==="all"||(filter==="mine"?r.owner_id===me.id:
    filter==="pending"?r.pending_id===me.id:r.pending_count>0))&&
    [r.reference,r.customer,r.subject,r.owner].join(" ").toLowerCase().includes(term.toLowerCase()));
  return list.length?list.map(r=>{
    const isMe=r.pending_id===me.id;
    const waiting=r.state==="waiting"||r.pending_id;
    const mine=r.owner_id===me.id, urgent=mine&&(r.late||r.follow_due);
    const warn=r.attention||urgent||r.returned_by;
    const status=isMe?"待我接手":r.returned_by?r.returned_by+"退回，待你处理":r.pending?"等"+r.pending+"接手":urgent?"现在跟进":
      r.state==="waiting"?"已设提醒":warn?"待核实":r.pending_count?r.inquiry?"有补件":"待核对":r.inquiry?"已登记":"已处理";
    const due=r.purpose==="inquiry"?"回复客户":"处理";
    return h`<button type="button" class="in-ticket ${r.id===item?.id?"current":""}" data-in="item" data-key="${r.id}" aria-pressed="${String(r.id===item?.id)}">
      <span class="in-flex"><strong>${roleName(r)}</strong><time>${stamp(r.latest)}</time></span>
      <span class="in-subject">${r.subject}</span>
      ${isMe||mine&&(waiting||r.pending_count||r.late||r.returned_by)?h`<span class="in-card-clock ${urgent?"in-urgent":""}">
        ${r.follow_at&&!r.late?"跟进 "+stamp(r.follow_at,true):due+" "+stamp(r.due_at,true)+(r.late?" 已超时":"")}</span>`:null}
      <span class="in-flex"><span class="in-pill ${warn?"warn":r.pending_count?"":"neutral"}">${status}</span><span>${r.owner} · ${r.count} 份</span></span>
    </button>`;
  }):h`<p class="in-no">${records.length?"没有符合条件的事项":"正在等候新来件"}</p>`;
}

import {badge} from "./updates.js";
export function layout(s){
  const {me,item:d}=s;
  return h`<div id="inbox" data-current="${s.item?.id||""}" data-mode="${s.mode}">
    <header class="in-bar">${brand()}
      <nav><a class="here" href="/inbox/">${icon("mail")} 主动收件</a>${me.role!=="finance"?h`<a href="/inquiries/">客户询价</a>`:null}</nav>
      <div class="in-spacer"></div>${badge()}<span class="in-training">隔离演练</span><div class="profile">${avatar(me.name)}<div>${me.name}<small>${roles[me.role]}<span class="profile-team"> · ${me.team}</span></small></div>
      <button data-act="logout" class="icon-button" aria-label="退出登录">${icon("exit")}</button></div>
    </header>
    <div class="in-toolbar"><div class="in-heading"><h1>收件工作台</h1><span class="in-caption">上海时间</span></div><div id="mail-status">${coverage(s.coverage)}</div>
      <div class="in-tools"><button type="button" class="launch" data-w="open">${icon("spark")} 我的助理</button><span id="in-new" role="status" hidden><span>有更新，请复核原件</span>${cmd("refresh","重新核对")}</span>${cmd("refresh","刷新","","","sync")}${me.actions.includes("intake.import")?cmd("import","补入原信","","","plus"):null}</div>
    </div>
    <div class="in-switch">${[["queue","事项"],["top","办理"],["mail","原件"],["draft","核对"],["log","记录"]].map(([key,title])=>cmd("mode",title,key,key===s.mode?"current":""))}</div>
    <div class="in-shell">
      <aside class="in-side" aria-label="收件事项">
        <label class="in-search">${icon("search",16)}<input id="in-search" type="search" value="${s.term}" aria-label="查找来件" placeholder="查找参考号、客户或主题"></label>
        <div class="in-filters">${[["all","全部"],["mine","我负责"],["pending","待我接手"],["open","待核对"]].map(([k,t])=>cmd("filter",t,k,k===s.filter?"current":""))}</div>
        <div id="in-list">${queue(s)}</div>
      </aside>
      ${d?detail(s):h`<section class="in-blank">${icon("mail",48)}<h2>暂无待核来件</h2>
        <p>新来件到达后，这里会显示原件和下一步。</p></section>`}
    </div>
  </div>`;
}

const conflicts=d=>Object.keys(d.draft.differences||{}).filter(k=>d.draft.differences[k].unresolved);
const wording={gross_kg:"毛重（含包装）",volume_cbm:"总体积",ready_at:"何时备齐可提货",boxes:"总箱数"};

// Only the open discrepancies and unverified fields, never a claim about what was sent.
export function followUp(d){
  const disputed=conflicts(d);
  if(!disputed.length)return "";
  const missing=d.inquiry?[]:["volume_cbm","ready_at"].filter(k=>d.draft.missing.includes(k)&&!disputed.includes(k));
  return "请客户确认"+disputed.map(k=>wording[k]||label(k)).join("、")+
    (missing.length?"，一并核对"+missing.map(k=>wording[k]).join("和"):"")+"。";
}

// A local draft for the customer. No internal notes or unverified prices.
export function questionFor(d){
  if(!d.reference||!followUp(d)||d.materials.some(m=>m.sealed))return "";
  const issues=conflicts(d).map(k=>{
    const values=[...new Set(d.draft.differences[k].candidates.filter(c=>!c.prior).map(c=>text(k,c.value)))];
    return (wording[k]||label(k))+(values.length>1?"分别写了 "+values.join("、"):"需核实");
  });
  const missing=d.inquiry?[]:["volume_cbm","ready_at"].filter(k=>d.draft.missing.includes(k)&&!conflicts(d).includes(k));
  return "您好，关于 "+d.reference+"，"+issues.join("，")+"，请确认以哪个为准。"+
    (missing.length?"也请告知"+missing.map(k=>wording[k]).join("和")+"。":"")+"谢谢！";
}

function reading(d){
  const docs=d.materials.filter(m=>!m.sealed&&m.intact&&["linked","pending"].includes(m.status));
  const doc=docs.at(-1);
  if(!doc)return null;
  const content=doc.excerpt||(!doc.multiple&&doc.original_body);
  if(!content)return null;
  const route=d.current?.route||d.draft.suggestions.route?.value;
  return h`<aside class="in-brief">
    <div class="in-flex"><b>${docs.length>1?"最新来信":"客户来信"}</b>
      ${cmd("read","看原件",d.materials.indexOf(doc),"in-small","file")}</div>
    <blockquote>${content.length>206?content.slice(0,206)+"…":content}</blockquote>
    ${route==="PVG-FRA"?h`<p>${icon("plane",15)} 上海浦东 (PVG) → 法兰克福 (FRA)</p>`:null}
  </aside>`;
}

function stageOf({item:d,me}){
  if(d.purpose!=="inquiry")return;
  if(d.pending_id===me.id)return "take";
  if(d.pending_id)return "pending";
  if(d.owner_id!==me.id)return "watch";
  if(d.returned_by)return "returned";
  if(d.state==="waiting")return "waiting";
  if(conflicts(d).length)return "conflict";
  if(!d.pending_count)return d.inquiry?"registered":null;
  return !d.available.length||d.issues.length?"restricted":"review";
}

function replacedReminder(event){
  return event.action==="intake.receive"&&event.before?.state==="waiting"&&event.after?.state!=="waiting"&&event.before.next_check;
}
function direction(s,stage){
  const {item:d,me}=s;
  if(!stage)return null;
  const hand=s.events.at(-1);
  const latest=s.events.findLast(e=>e.action==="intake.receive"||e.action==="intake.wait");
  const wait=cmd("wait","设置跟进提醒","","","time");
  const open=h`<a class="in-button ${stage==="registered"?"in-continue":""}" href="/inquiries/${d.inquiry}">打开询价 ${icon("chevron",15)}</a>`;
  const edit=(title,primary=true)=>cmd("fields",title,"",primary?"primary":"","chevron");
  const tell=(state,title,body,actions,impact)=>h`<section class="in-next" aria-label="当前办理">
    <div class="in-choice">
      <span class="in-phase">${state}</span>
      ${d.materials.some(m=>m.status==="pending"&&m.reading?.state==="unknown")?h`<p class="in-amber">自动读取结果不明。请按原件核实，避免重复调用。</p>`:null}
      <h2>${title}</h2>
      ${body}
      ${latest&&replacedReminder(latest)&&d.pending_count&&d.owner_id===me.id&&!d.schedule?.follow_at?h`<p>收到新来件，原 ${stamp(latest.before.next_check,true)} 跟进提醒已结束。请核对来信，回复期限不变。</p>`:null}
      ${impact?h`<p class="in-outcome">${impact}</p>`:null}
      ${actions?h`<div class="actions">${actions}</div>`:null}
    </div>${reading(d)}
  </section>`;
  const action=d.inquiry?open:null;
  const disputed=conflicts(d);
  if(stage==="take"){
    const q=d.current;
    return tell("待你决定是否接手","由你接手这票客户询价吗？",h`
      <p>${d.owner} 请你跟进${d.party.customer||"本票"}。${q?[q.cargo,text("boxes",q.boxes),text("gross_kg",q.gross_kg),q.preference].filter(Boolean).join(" · "):"接手后需要先核实来件。"}</p>
      ${q?h`<p>${q.missing.length?"销售还需核对 "+q.missing.length+" 项运输资料（"+q.missing.map(label).join("、")+"）":q.holds.length?"有变更待核":"运输资料已核对"}。请查看客户与付款方的核实进度。打开询价仅供查看，点击接手并确认后才转交。</p>`:null}
      ${d.pending_count?h`<p class="in-amber">还有来件待核，接手后请先核对原件。</p>`:null}`,
      [cmd("handover","接手","accept","primary"),cmd("handover","退回","decline"),action],
      (d.schedule?.late?"回复已超时，接手后请立即跟进。":"接手后由你负责在 "+stamp(d.due_at,true)+" 前回复客户。")+"退回请说明原因，仍由"+d.owner+"跟进。");
  }
  if(stage==="pending")return tell("待接手","等"+d.pending+"接手",
    h`<p>接手前仍由${d.owner}跟进，原回复期限不变。${d.pending_count?"还有来件待核，请留意变化。":""}</p>`,action);
  if(stage==="watch")return tell("当前由"+d.owner+"负责",d.owner+" 正在跟进",h`<p>你可查看本票依据。需要核实的内容由当前负责人处理。</p>`,action);
  if(stage==="returned"){
    return tell("待你重新安排",d.returned_by+" 已退回",h`<p><b>${d.returned_by}的留言</b>　${hand.reason}</p>`,
      [d.inquiry?h`<a class="in-button in-continue" href="/inquiries/${d.inquiry}#sources">核对本票原件</a>`:null,
        cmd("handover","派发","offer","","people"),action],"请先核对退回原因，解决后再派发。接手前由你负责，原回复期限不变。");
  }
  if(stage==="waiting"){
    const reason=[...s.events].reverse().find(e=>e.action==="intake.wait")?.reason;
    const due=d.schedule?.follow_due||d.schedule?.late;
    const time=stamp(d.schedule?.follow_at||d.next_check,true);
    const checkInbox=due&&s.coverage&&!s.coverage.complete;
    const next=checkInbox?"到时间了，先刷新收件记录":"到时间了，先查有无新回复";
    return tell(due?"需要你跟进":"已安排 "+time+" 跟进",due?next:disputed.length?"等补充来信，再核对差异":"留意后续来信",h`
      <div data-mail-warning>${mailWarning(s.coverage)}</div>
      ${disputed.length?h`<div class="in-disputes">${differences(d,false,true)}</div>`:null}
      <p>${reason||followUp(d)||"收到补充资料后，请核对原文。"}</p>
      ${due?h`<p class="in-amber">原定 ${time} 跟进。仅凭提醒不能判断客户是否已回复。请核对最新来信，再决定是否继续跟进。</p>`:null}`,
      [cmd("refresh",checkInbox?"刷新收件记录":"查看有无新来信","","primary","sync"),
        questionFor(d)?cmd("question","查看询问内容","","","mail"):null,
        cmd("wait",due?"安排下次跟进":"调整跟进时间","","","time"),d.available.length?edit("先核对已有资料",false):null,action],
      "仅设置跟进提醒，没有发信。有新来信请核对原件，演练中不要联系真实客户。");
  }
  if(stage==="review"&&d.unchanged){
    const doc=d.materials.find(m=>m.status==="pending");
    return tell("由你核对","客户只是在问进度吗？",h`<blockquote>${doc?.excerpt}</blockquote><p>请核对整封原信。只问进度才能保留仍有效的核价。若要求发生变化，请按补件处理。</p>`,
      [cmd("unchanged","核实仅催进度","","primary"),edit("按补件核对",false)],"不会登记已回复，也不延长客户期限。");
  }
  if(stage==="conflict"){
    const impact=disputed.some(k=>["gross_kg","volume_cbm"].includes(k))?
      "空运计费要比较含包装的重量和按体积折算的重量。用错数字会影响报价。":"箱数会影响运价是否适用，先核实再办理。";
    const ask=questionFor(d);
    return tell("演练 · 不要联系真实客户",disputed.map(label).join("、")+"不一致，先问清楚",h`
      <div class="in-disputes">${differences(d,false,true)}</div>
      <p>${impact}</p><p><b>建议</b>　${followUp(d)}</p>`,
      [ask?h`<span class="in-split">
        ${cmd("wait","看询问草稿并设提醒","ask","primary","mail")}
        <button type="button" data-in="wait" data-key="" class="in-clock" title="只设置跟进时间" aria-label="约定复查" aria-description="只设提醒，不看草稿，工作台到点提醒，不会发信">只设提醒</button>
      </span>`:wait,d.available.length?edit("先核对已有资料",false):null,action],
      "工作台到时提醒你复查进度。系统不发信、"+(d.inquiry?"不改原值。":"不登记。"));
  }
  if(stage==="review"||stage==="restricted"){
    if(stage==="restricted")return tell("待你核对","先核对来件限制",
      h`<p>${d.issues[0]||d.next_step}。未解决前保留待核。</p>`,
      [d.available.length?edit("核对本次来件"):null,wait,action],
      "只对可见原件办理，暂停核价的指令只能关联原件。");
    const chosen=d.draft.suggestions;
    if(d.inquiry){
      const changes=Object.keys(chosen).filter(k=>d.current?.[k]!=null&&text(k,d.current[k])!==text(k,chosen[k].value));
      return tell("需要你核实","客户这次改了什么？",h`
        ${changes.map(k=>h`<p><b>${label(k)}</b>　原值 ${text(k,d.current[k])} → 待核 ${text(k,chosen[k].value)}</p>`)}
        <p>只勾选本票有原话支持的变更。用于核价须另勾选，确认前保留原值。</p>`,
        [edit("核对变更内容"),action],"更改影响计费时，旧报价暂停使用，核实后要重新核价。");
    }
    const missing=d.draft.missing.map(label);
    const added=Object.entries(chosen).filter(([,c])=>d.materials.findIndex(m=>m.document===c.document)>0);
    return tell("需要你核实","可以登记这份询价了吗？",h`
      ${added.length?h`<p><b>补件待核</b>　${added.map(([k,c])=>label(k)+" "+text(k,c.value)).join(" · ")}</p>`:null}
      <p>${missing.length?"待补齐或核实"+missing.join("、")+"。":"请对照原文核实各项内容。"}确认哪些资料可直接用于核算运费。</p>`,
      edit("核对登记内容"),"可交给"+(d.recommend.name||"销售")+"跟进。接手前仍由你负责，登记不会自动回复客户。");
  }
  if(d.inquiry)return tell("你负责跟进","已登记，继续办理询价",
    h`<p>${me.role==="duty"?"可重新派发给销售，接手前请继续跟进。":"请从本票查看客户、付款方和运输要求，按当前进度继续。"}</p>`,
    action,"登记或核实资料都不会代替对客户的回复。");
}

function detail(s){
  const {item:d,me}=s;
  const canOffer=d.owner_id===me.id||me.role==="lead";
  const stage=stageOf(s);
  const offer=d.state!=="resolved"&&d.purpose==="inquiry"&&canOffer&&me.role!=="finance";
  const active=!["linked","resolved"].includes(d.state);
  return h`<main class="in-main" id="work" data-item="${d.id}" data-version="${d.version}">
    <header class="in-case">
      <div><div class="in-heading"><h2>${roleName(d)}</h2>${d.party.customer?h`<span>${d.party.customer} · ${d.party.contact}</span>`:null}
        <span class="in-tag">${d.returned_by?"待你重新安排":d.pending?"等待接手":d.inquiry?"已登记":"待办理"}</span></div>
        <div class="in-times"><span>主责 <b>${d.owner}</b></span>${d.pending?h`<span>待接 <b>${d.pending}</b></span>`:null}
          <span>到件 ${stamp(d.received_at,true)}</span><span class="${d.due_at<me.at?"in-amber":""}">${d.purpose==="inquiry"?"回复客户":"办理"}期限 ${stamp(d.due_at,true)}${d.schedule?.late?" · 已超时":""}</span>
          ${d.state==="resolved"?h`<span>已凭据核结</span>`:d.schedule?.follow_at?h`<span class="${d.schedule.follow_due?"in-amber":""}">跟进 ${stamp(d.schedule.follow_at,true)}${d.schedule.follow_due?" · 已到时间":""}</span>`:null}</div>
      </div><div class="in-actions">
        ${offer&&stage!=="returned"?cmd("handover","派发","offer","","people"):null}
        ${active&&d.owner_id===me.id&&["finance","unmatched"].includes(d.purpose)&&d.materials.every(x=>x.intact&&!x.sealed)?cmd("resolve","凭据核结"):null}
        ${active&&canOffer&&!["conflict","waiting","restricted"].includes(stage)?cmd("wait","设置跟进提醒","","","time"):null}
        ${cmd("history","记录","","wide-only","stack")}
      </div>
    </header>
    <div class="in-scroll" tabindex="-1">
    ${s.reminderResult?h`<div class="in-warning" role="status"><b>刚才的提醒预览 · ${s.reminderResult}</b> 请先核对最新来件。</div>`:null}
    <div class="${stage?"in-stage":""}">
    ${direction(s,stage)}
    <div id="in-receipt" role="status">${s.receipt?h`<div class="in-done">${icon("check")} ${s.receipt.title} · 回执 ${s.receipt.id.slice(0,8)} ${cmd("history","查看记录","","in-small")}</div>`:null}</div>
    ${stage?h`<div class="in-more">${icon("stack",16)} <b>原件与办理资料</b>
       ${cmd("details","查看下方详情","","in-small","chevron")}</div>`:null}
    </div>
    <div class="in-panels">
      <section class="in-mails" aria-label="原件核对" tabindex="-1">${letters(s)}</section>
      <section class="in-review" aria-label="业务核对" tabindex="-1">${review(s)}</section>
    </div>
    <div class="in-mobile-log">${log(s)}</div>
    </div>
  </main>`;
}

function mark(text,focus){
  const at=focus?text.indexOf(focus):-1;
  return at<0?text:h`${text.slice(0,at)}<mark id="in-highlight">${focus}</mark>${text.slice(at+focus.length)}`;
}

export function letters(s){
  const d=s.item, docs=d.materials, i=s.letter, doc=docs[i]||docs.at(-1);
  const focus=s.focus;
  return h`<div class="in-panel-head"><h3>${icon("mail",17)} 原始来件 <small>${docs.length} 份</small></h3>
    <div class="in-flex">${!doc.sealed?h`<a href="${download(doc.document)}" download>下载原信</a>`:null}
      ${d.purpose==="inquiry"?cmd("top","回到办理","","in-small","back"):null}</div></div>
    <div class="in-docs">${docs.map((m,j)=>cmd("letter",number(j)+" "+(m.sealed?"待补证":m.status==="filed"?"仅留档":m.status==="copy"?"已核转发":m.status==="possible_copy"?"疑似转发":j===0?"首封":m.status==="linked"?"已关联":"补件"),j,j===i?"current":""))}</div>
    ${doc.sealed?h`<div class="in-pad"><h3>原件已隔离</h3><p>${doc.issues.join("。")}</p>
    <p>本事项由 ${d.owner} 继续跟进。</p></div>`:h`
    <article class="in-pad"><h3>${doc.subject}</h3>
    <div class="in-meta">${doc.sender||"发件人待核"} · ${stamp(doc.received_at,true)}</div>
    ${doc.party?.contact?h`<div class="in-identity">${icon("people",15)} ${doc.party.contact} · ${!doc.party.roles.includes("inquire")?"待核实询价权限":doc.party.roles.includes("amend")?"可询价、可更改":"可询价，需核实更改权"}</div>`:null}
    ${doc.status==="possible_copy"?h`<section class="in-scope"><b>请核实转发是否有新要求</b><p>仅在原文一致、没有新的业务要求时归并。</p>
      ${cmd("letter","对照原信",docs.findIndex(m=>m.document===doc.prior))}
      ${s.me.id===d.owner_id||s.me.role==="lead"?[cmd("copy","同一来件","same"),cmd("copy","保留为补件","separate")]:null}</section>`:null}
    ${doc.status==="copy"?h`<p class="in-scope">已核为同一来件。到达轨迹在原信中，转交原件仍可查。</p>`:null}
    ${doc.status==="detached"?h`<p class="in-amber">此关联已解除，原始证据保留。</p>`:null}
    <div class="in-original" id="loc-body">${mark(doc.original_body,focus?.source==="body"?focus.quote:"")}</div>
    ${doc.multiple?h`<div class="in-scope"><b>仅核对 ${d.reference}</b><div>${doc.excerpt||"需先澄清适用范围"}</div></div>`:null}
    ${doc.parts.map(p=>h`<div class="in-part"><div class="in-flex"><strong>${icon("file",16)} ${p.name}${doc.historical_parts?.includes(p.number)?" · 旧附件，仅供核对":""}</strong>
      <a href="${download(doc.document,p.number)}" download>下载附件</a></div>
      ${doc.locations.filter(x=>x.part===p.number).map(l=>h`<div class="in-fragment" id="loc-${l.key}">
        <small>${l.label.split(" · ").slice(1).join(" · ")}</small>
        ${l.text?h`<div>${mark(l.text,focus?.source===l.key?focus.quote:"")}</div>`:h`
          <img class="in-photo" alt="附件原图，待人工核对" data-path="${download(doc.document,p.number)}" data-mime="${p.mime}">
          <small>${cmd("photo","查看大图",p.number,"in-small")} 尚未自动识读，请对照原图。</small>`}</div>`)}
      ${!doc.locations.some(l=>l.part===p.number)?h`<p class="in-amber">${doc.issues.join("。")||"无法读取附件"}</p>`:null}
    </div>`)}
    <details class="in-provenance"><summary>查看收件记录</summary>
      <p>到达轨迹 ${doc.arrivals.length} 次 · 原件指纹用于核对两次收到的文件是否相同。</p>
      ${doc.arrivals.map(x=>h`<div><b>${x.channel==="imap"?"邮箱 · UID "+x.uid:"人工补入"}</b>　${stamp(x.received_at,true)}
        <small>${x.reason} · ${x.owner} · ${x.sha.slice(0,14)}</small></div>`)}
      <small>SHA-256 · ${doc.sha}</small></details>
    ${analysis(doc)}
    </article>`}`;
}

function analysis(doc){
  const r=doc.reading,usage=r.usage||{},missed=r.result?.invalid?.length;
  return h`<details class="in-provenance"><summary>${r.state==="off"?"查看处理方式":statuses[r.state]}${missed?" · "+missed+" 项未采用":""} · ${usage.model||(r.state==="off"?"人工核对":"处理记录")}</summary>
    ${r.state==="off"?h`<p class="in-warning">请按原信和附件核对资料。这封信未用 AI 读取（企业模型已关闭）。</p>`:h`<p>${r.detail}</p>`}${usage.tokens?h`<small>${usage.tokens} tokens · ${(usage.elapsed_ms/1000).toFixed(1)} 秒 · ${usage.core}</small>`:null}
    ${usage.request?h`<small>调用 ${usage.request}</small>`:null}
    ${r.result?.items?.map(o=>h`<div class="in-fact">${label(o.field)} · ${o.value}${o.prior?"（已更正或否定，不采用）":""}
      <small>${position(doc,o.source)} · ${o.quote}</small></div>`)}
    ${r.result?.invalid?.map(o=>h`<small>${label(o.field)} · ${o.reason}，未采用</small>`)}
  </details>`;
}

function differences(d,editable,brief=false){
  return Object.entries(d.draft.differences||{}).filter(([,g])=>!brief||g.unresolved).map(([k,group])=>h`<section class="${brief?"in-pair":"in-diff"}" aria-label="${label(k)}出处">
    ${brief?null:h`<div class="in-flex"><b>${label(k)}有差异</b><small>${group.unresolved?"等客户澄清":"已有补件，请核对"}</small></div>
      ${editable?h`<small>${group.unresolved?"没有明确依据时请保留，等客户确认。":"可直接核对补件，不用先退回旧值。"}退回只排除指定来源的数值，不会退信。</small>`:null}`}
    ${group.candidates.map(c=>{
      const idx=d.materials.findIndex(x=>x.document===c.document), m=d.materials[idx];
      const key=d.draft.options.indexOf(c);
      const code=key>=0?key:d.draft.options.findIndex(o=>o.document===c.document&&o.source===c.source&&o.field===c.field&&o.value===c.value);
      const same=group.candidates.filter(o=>text(k,o.value)===text(k,c.value));
      const origin=sourceName(d,c)+(same.filter(o=>o.document===c.document).length>1?" "+position(m,c.source):"");
      const remove=same.length>1?"排除 "+origin+"的 "+text(k,c.value):"退回 "+text(k,c.value);
      return h`<div class="in-diffrow">
        ${cmd("locate",h`<strong>${text(k,c.value)}</strong><span>${brief?(c.source==="body"?"邮件正文":"附件 "+position(m,c.source)):(number(idx)+" · "+position(m,c.source))}</span>`,code,brief?"in-source":"in-quote")}
        ${c.rejected?h`<small>已排除</small>`:editable?cmd("reject",remove,code,"in-small"):null}</div>`;
    })}</section>`);
}

// Offer literal slices in source order. Only the person choosing one assigns it a meaning.
export function excerpts(d){
  return d.materials.flatMap((m,index)=>{
    if(!m.intact||m.sealed||!d.available.includes(m.document)||!m.excerpt)return [];
    const pieces=m.excerpt.split(/[，,。；;！？\n]/u).map(x=>x.trim()).filter(x=>x&&x.length<=240&&m.original_body.includes(x));
    // Keep the whole letter visible. Do not offer known numbers and route fragments as names.
    const facts=d.draft.options.filter(o=>o.document===m.document&&o.source==="body"&&o.quote&&
      !["preference","cargo"].includes(o.field));
    const phrases=pieces.filter(part=>!facts.some(o=>part.includes(o.quote)));
    return pieces.length&&pieces.length<=30?[{document:m.document,index,pieces:phrases,body:m.excerpt}]:[];
  });
}

function fieldRow(d,k){
  const picked=d.draft.suggestions[k],value=picked?.value||"", review=picked?.reviewed;
  const locations=d.materials.flatMap((m,index)=>m.sealed||m.status!=="pending"?[]:
    m.locations.filter(l=>l.text&&l.key!=="subject"&&(!m.multiple||l.key==="body")).map(l=>({
      value:m.document+":"+l.key,title:number(index)+(l.key==="body"?" 正文":" · "+l.label),full:m.subject+" · "+l.label
    })));
  const selected=picked?picked.document+":"+picked.source:locations[0]?.value;
  return h`<div class="in-field" data-field="${k}">
    <label class="in-check"><input type="checkbox" name="use_${k}" aria-label="采用${label(k)}" ${review?"checked":""}>${label(k)}</label>
    <div class="in-value"><input name="${k}" aria-label="${label(k)}" type="${k==="ready_at"?"datetime-local":"text"}" value="${k==="ready_at"?value.slice(0,16):value}" placeholder="待核实" autocomplete="off" maxlength="240">
      ${units[k]?h`<span>${units[k]}</span>`:null}</div>
    <div class="in-reference">
      <select name="src_${k}" aria-label="${label(k)}依据">${locations.map(l=>h`<option value="${l.value}" title="${l.full}" ${selected===l.value?"selected":""}>${l.title}</option>`)}</select>
      ${cmd("field",review?"已核":"定位",k,"in-small")}</div>
    ${["cargo","preference"].includes(k)&&!value&&excerpts(d).length?h`<div class="in-excerpt">${cmd("excerpt","从原文选择"+label(k),k,"in-pick","file")}<span class="in-check-note" id="excerpt-${k}" role="status"></span></div>`:null}
    ${k==="ready_at"?h`<small>货物备齐、可以提货的时间（上海时间）</small>`:null}
    ${d.current?h`<small>原值　${text(k,String(d.current[k]??""))}</small>`:null}
  </div>`;
}

function review(s){
  const d=s.item, mine=s.me.id===d.owner_id;
  const states=d.materials.filter(m=>!m.sealed&&m.status==="pending").map(x=>x.reading);
  const running=states.some(r=>r.state==="running"||r.state==="queued");
  const used=states.find(r=>r.state==="ready"&&r.usage?.model);
  const editable=d.available.length&&d.purpose==="inquiry"&&(mine||s.me.role==="lead");
  const attention=d.issues;
  const notices=Array.from(new Set(states.filter(r=>!["ready","running","queued","off"].includes(r.state)).map(r=>r.detail)));
  return h`<div class="in-panel-head"><h3>${icon("file",17)} ${d.purpose!=="inquiry"?"待核事项":d.inquiry?d.pending_count?"核对变更":"登记内容":"核对登记内容"}</h3>
    <span class="in-pill">${running?"提取中":used?used.usage.model:d.inquiry&&!d.pending_count?"已关联":"人工核对"}</span></div>
    <div class="in-pad in-review-body">
      ${running?h`<p class="in-progress" role="status">已保存原件，后台正在提取。也可先人工核对。</p>`:null}
      ${notices.map(message=>h`<div class="in-warning">${message}</div>`)}
      ${!d.inquiry&&d.recommend.name?h`<div class="in-route">${avatar(d.recommend.name)}<div><b>建议接手　${d.recommend.name}</b><small>${d.recommend.reason}，接手前仍由 ${d.owner} 负责</small></div></div>`:null}
      ${differences(d,editable)}
      ${attention.length?h`<ul class="in-issues">${attention.map(t=>h`<li>${t}</li>`)}</ul>`:null}
      ${!editable?h`<h3>${d.next_step}</h3>${summary(d)}`:editor(s)}
    </div>`;
}

function summary(d){
  const record=d.current||d.draft.suggestions||{};
  return h`<div class="in-summary">${Object.keys(fields).filter(k=>record[k]).map(k=>h`<div><span>${label(k)}</span><b>${text(k,record[k].value||record[k])}</b></div>`)}</div>
    ${d.inquiry?h`<a class="in-link" href="/inquiries/${d.inquiry}#sources">打开已关联原件 ${icon("chevron")}</a>`:null}`;
}

function editor(s){
  const d=s.item;
  const keys=Object.keys(d.draft.labels);
  const suggested=keys.filter(k=>d.draft.suggestions[k]);
  const update=d.inquiry&&suggested.length>0&&suggested.length<keys.length;
  return h`<form id="in-edit" data-inbox="review">
    ${d.inquiry?h`<section class="in-scope"><strong>把哪些来信补入 ${d.reference}？</strong>
      ${d.materials.map((doc,i)=>doc.status==="pending"&&!doc.sealed?h`<label class="in-check"><input type="checkbox" name="original" value="${doc.document}" ${d.available.length===1?"checked":""}>${number(i)} · ${doc.subject}</label>`:null)}
      <small>只选来信会保存原件。要采用新值，请再勾选下方对应项。${d.issues.length?"暂停指令只关联原件。收到明确许可后，再关联并核实恢复。":""}</small></section>`:null}
    ${!d.inquiry?h`<p class="in-field-tip">请对照${d.available.length>1?"首封和补件":"来信"}，补齐品名与客户要求。摘录只填入表单，勾选表示你已核实，最后确认才会登记。</p>`:null}
    <div class="in-progress-row" role="status"></div>
    ${d.inquiry?h`<p class="in-change-summary" role="status"></p>`:null}
    <div class="in-flex in-note"><span class="in-bulk-scope">请逐项核实，只勾选这次要采用的资料。</span>
      ${cmd("check-all","选用有值项","","in-small")}</div>
    ${(update?suggested:keys).map(k=>fieldRow(d,k))}
    ${update?h`<details class="in-extra"><summary>还需改其他资料？查看其余 ${keys.length-suggested.length} 项</summary>
      ${keys.filter(k=>!suggested.includes(k)).map(k=>fieldRow(d,k))}</details>`:null}
    ${!d.inquiry?h`<label>确认登记后派给<select name="assignee">
      <option value="">由当前主责继续跟进</option>
      ${people(s,d.pending_id||d.recommend.id)}</select></label>`:null}
    <label class="in-check in-use"><input type="checkbox" name="reuse">${d.inquiry?"允许核价时直接使用本次核实的新值":"允许销售核算运费时沿用本次核对结果"}</label>
    <small>只涉及本次勾选的货物和运输资料。不勾选，销售还要核对一遍。${d.inquiry?"用新值重算，不恢复旧报价。":""}客户身份、付款方和中转要求始终单独确认。</small>
    <div class="in-flex in-reason"><label for="in-reason">核对依据</label>${cmd("reason","按选中的原件填写","","in-small")}</div>
    <textarea id="in-reason" name="reason" rows="2" maxlength="240" placeholder="${d.inquiry?"说明这次改了什么、依据哪一份补件":"说明按哪封来信核对，遇到差异时以什么为准"}" required></textarea>
    <div class="in-inline" role="alert"></div>
    <div class="in-bottom"><button type="submit" name="method" value="partial">保存部分核对</button>
      ${!d.inquiry&&conflicts(d).length?h`<span class="in-amber">澄清后才能登记</span>`:h`<button class="primary" type="submit" name="method" value="confirm">${d.inquiry?"预览关联":"预览登记"} ${icon("chevron",15)}</button>`}</div>
  </form>`;
}

export function people(s,selected){
  return s.me.members.filter(p=>["lead","sales","duty"].includes(p.role)&&p.id!==s.item.owner_id)
    .map(p=>h`<option value="${p.id}" ${selected===p.id?"selected":""}>${p.name} · ${roles[p.role]}</option>`);
}

export function log(s){
  const entries=[...s.events,...s.checks.map(t=>({...t,system:true}))].reverse().sort((a,b)=>b.at.localeCompare(a.at));
  return h`<div class="in-log">
    ${s.item.schedule?h`<p>系统下次检查进度 · ${stamp(s.item.schedule.next_check,true)}。系统检查不会联系客户。</p>`:null}
    ${entries.map(e=>{
    if(e.system)return h`<section><div class="in-flex"><b>系统检查进度 · ${e.level}</b><small>${stamp(e.at,true)}</small></div>
      <p>当时仍未办完，继续检查。未代人联系。</p><details><summary>检查回执</summary><small>${e.receipt}</small></details></section>`;
    const rows=Object.values(e.after.decisions?.accepted||{}).filter(c=>c.reason===e.reason);
    const refused=(e.after.decisions?.rejected||[]).filter(c=>c.reason===e.reason);
    const operation=e.action==="intake.wait"?"设置 "+stamp(e.after.next_check,true)+" 跟进":
      e.action==="intake.decide"?"记录核对结果":titleOf[e.action];
    return h`<section><div class="in-flex"><b>${e.actor} · ${operation||e.reason}</b><small>${stamp(e.at,true)}</small></div>
      ${operation&&e.action!=="intake.wait"?h`<p>${e.reason}</p>`:null}
      ${replacedReminder(e)?h`<p>收到新来件，原 ${stamp(e.before.next_check,true)} 跟进提醒已结束。系统检查不会替你回复客户。</p>`:null}
      ${e.action==="intake.wait"?h`<p>跟进原因 · ${e.reason}</p><p>仅设置提醒，未发信。</p>`:null}
      <p>主责 ${e.after.owner}　${e.after.pending?"待接 "+e.after.pending:""}　${e.after.materials.length} 份原件</p>
      ${rows.length?h`<p>原文只作本项依据。其他数值请看各项核对结果。</p>`:null}
      ${rows.map(x=>h`<div><b>${label(x.field)} · ${x.mode==="manual"?"手工核实":"已采用"} ${text(x.field,x.value)}</b>
        <small>${sourceName(s.item,x)}原文「${x.quote}」</small></div>`)}
      ${refused.map(x=>h`<div>已排除 ${sourceName(s.item,x)} · ${label(x.field)} ${text(x.field,x.value)}　${x.quote}</div>`)}
      <details><summary>版本 ${e.version} · 查看回执</summary><small>${e.receipt}</small></details></section>`;
  })}</div>`;
}
