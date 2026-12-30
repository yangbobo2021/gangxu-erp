// SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
// The board presents one decision at a time. Only typed actions can change a business record.
import {h,$,api,original,avatar,brand,field,icon,modal,notify,roles,stamp,clearNotice as dismissNotice} from "./ui.js";

import * as prepare from "./prepare.js";
import {badge} from "./updates.js";
import {columns} from "./inquiry.js";
import {returnInfo,customerTiming,returnFacts} from "./coordination.js";
import {weightNote} from "./comparison.js";
import {action,day,usd,ticketLine,routeDuty,replyLink,draftSummary,saved,handoff,trail,request,submitRequest,respond,stateText} from "./handoff.js";

const delta=v=>Number(v)===0?"持平":(Number(v)>0?"增加 ":"减少 ")+usd(Math.abs(Number(v)));
let app,epoch=0,timer;

export function stop(){
  clearTimeout(timer);
  if(app){
    clearTimeout(app.debounce);
    app.events.abort();
    app=null;
  }
  ++epoch;
}

function heading(s){
  const m=s.me,d=s.item;
  return h`<div class="decision-top"><div>${brand()}<a class="on" href="/decisions/">我的工作</a>
    <a href="/inquiries/">客户询价</a>
    ${badge()}<span class="env-note">本机演练 · 无业务外发</span>
    <span class="profile">${avatar(m.name)}<span class="decision-person"><b>${m.name}</b><small>${roles[m.role]}</small></span>
      <button type="button" class="icon-button" data-act="logout" aria-label="退出登录" title="退出登录">${icon("exit")}</button>
    </span></div></div>
  <div class="decision-bread"><div>${icon("stack",16)} 我的工作 ${d?h`${icon("chevron",14)}<b>${d.reference}</b>`:null}</div>
    <div>${s.at?h`<span>上海　${day(s.at)}</span>`:null}${action("刷新","refresh","text","","sync")}</div>
  </div>`;
}

function summary(d){
  const good=d.options.filter(o=>o.verified);
  const before=good.find(o=>o.previous)?.previous;
  return h`<div class="decision-summary"><div class="decision-route">
    <span>${icon("plane",17)} ${d.route.replace("-"," → ")}</span>
    <b>${d.customer}</b> · ${d.reference} · ${d.service}</div>
    <div class="decision-quantity">${before&&+before.gross_kg!==+d.gross_kg?h`<del>${+before.gross_kg} kg</del> → `:null}<strong>${+d.gross_kg} kg</strong>
    ${action(before&&+before.gross_kg!==+d.gross_kg?"改重原文":"客户原件","origin","text","","file")}</div></div>`;
}

const pending=s=>s.q.holds.length>0||s.q.missing.length>0;

const activeRate=d=>["offered","accepted"].includes(d.rate_work?.state);
function rateTitle(s){
  const w=s.item.rate_work;
  if(w.state==="accepted")return w.owner+"负责核价";
  return w.pending_id===s.actor?"待我接手核价":"等待"+w.pending+"接手核价";
}

function affected(s){
  if(!s.pending||!s.item.seller)return;
  const d=s.item,impacts=s.pending.cost_changes;
  return h`<div class="weight-impact">
    <b>上次交回的核价 · 暂不能沿用</b>
    <p>${Object.keys(impacts).length} 份可估算改重影响 · ${d.options.filter(o=>o.verified).length} 份可直接沿用</p>
    ${d.checks.map(c=>{
      const prior=d.options.find(o=>o.link===c.link)?.previous;
      const estimate=impacts[c.link];
      return h`<p><strong>${c.code}</strong>${prior?.version_basis===d.delivery.basis?" · 第 "+prior.sequence+" 版暂停":""}
        ${estimate?h`<br>试算每票采购成本 USD ${usd(c.cost)} → 约 ${usd(estimate.cost)}，${delta(estimate.delta)}（计费 ${estimate.charged} kg）`:
          " · 条件待复核，不估差额"}</p>`;
    })}
    ${Object.keys(impacts).length?h`<p>仅假设按补件改重，其他条件不变。差额只供核对，采信后仍需重新核价。</p>`:null}
  </div>`;
}

function needsAnswer(s){
  const d=s.item;
  return d.seller&&s.pending?.item&&pending(s)&&!activeRate(d)&&!s.editor&&!d.review;
}

function nextStep(s){
  const d=s.item;
  if(pending(s)){
    const fields=new Set([...s.q.missing,...s.q.holds.flatMap(h=>h.fields)]);
    const source=s.pending?.item?"/inbox/"+s.pending.item:"/inquiries/"+d.inquiry+"#sources";
    return h`${needsAnswer(s)?h`<div class="decision-lead">
      <h1>是否采信客户的新来件？</h1>
      <p>${s.pending?.item?"先打开补件原件，核对发件人、更改权限和本票原话。":"先核对原话和变化。"}确认前保留原登记值，受影响的报价暂停使用。</p>
    </div>`:null}
    <section class="handoff-warning" aria-label="待核事项">
      <b>${d.owner} 跟进 · ${[...fields].map(k=>columns[k]||k).join("、")}待核</b>
      <p>${s.q.checks.gross_kg?"上次核定 "+Number(s.q.checks.gross_kg.value)+" kg。":""}${needsAnswer(s)?"":"相关报价暂停。"}</p>
      ${s.pending?.quote?h`<p>补件原话，尚未采信</p><blockquote>${s.pending.quote}</blockquote>`:null}
      ${affected(s)}
      ${d.seller?h`<a class="${needsAnswer(s)?"decision-link":""}" href="${source}">${s.q.holds.length?"核对待办补件":"重新核实要求"}</a>`:null}
    </section>`;
  }
  if(d.seller&&!activeRate(d)&&(d.rate_work?.state==="returned"||!d.options.some(o=>o.verified))){
    return h`<div class="handoff-warning">${d.rate_work?.reason?h`<p>本次核价已退回 · ${d.rate_work.reason}。${returnInfo(d.rate_work.progress)}</p>`:null}
      ${d.owner} 跟进 · 请按本轮依据核对可用回价。
      <a href="/inquiries/${d.inquiry}#compare">重新安排核价</a></div>`;
  }
}

const editable=d=>["price","priced","sentback","historical"].includes(d?.state)&&d.seller&&!d.delivery.commissioned&&!activeRate(d);

function priorInput(s){
  const w=s.desk.prior_edit;
  if(!w||!editable(s.item)||pending(s)||s.editor&&s.editor.link!==w.link)return;
  const o=s.item.options.find(x=>x.verified&&x.link===w.link);
  if(!o)return;
  return h`<section class="handoff-warning" aria-label="上次私人输入" data-prior>
    <b>本票依据已变化 · ${o.supplier} ${o.code}</b>
    <p>你上次输入的售价 ${w.sale?"USD "+usd(w.sale):"未填"} · ${w.reason||"未填理由"}</p>
    <p>仅本人可见，尚未代入。取回后请重新核对有效期。</p>
    ${action("取回售价和理由","recover","",o.link)}
  </section>`;
}

function receipt(s){
  const d=s.item,good=d.options.filter(o=>o.verified);
  const reason=d.delivery.reason;
  const editing=!activeRate(d)&&s.editor&&good.find(o=>o.link===s.editor.link);
  return h`<aside class="decision-status">
    <h3>办理进度</h3>
    <div class="status-steps">
      <section class="${pending(s)?"":"ok"}"><b>${pending(s)?"客户要求待核":"客户要求已核对"}</b><p>${s.q.cargo} · ${s.q.boxes} 箱 · ${+s.q.volume_cbm} m³</p>
      <p>${d.preference} · ${d.owner} 对客</p></section>
      <section class="${good.length?"ok":""}"><b>${good.length&&!d.rate_work?"":"上次 · "}${d.checker} 已交回核价</b>
      <p>${day(d.checked_at)}　${good.length} 份当前有效</p>
      ${reason?h`<details><summary>核价人交回说明</summary>
        <p>${reason}</p>${returnFacts(d.checks,d.options,d.delivery.gross_kg)}</details>`:null}
      ${action("查看核价回执","evidence","text","","file")}</section>
      <section class="${d.state==="selected"&&!activeRate(d)?"ok":""}"><b>${activeRate(d)?rateTitle(s):d.rate_work?.state==="returned"&&!d.seller?"本轮核价已退回":editing?editing.code+" 编辑中 · 未保存为新稿":stateText[d.state]}</b>
      ${editing?good.filter(o=>o.current).map(o=>h`<p>已保存 ${o.code} 第 ${o.current.sequence} 版</p>`):null}
      <p>${d.review&&["offered","accepted"].includes(d.review.state)?d.review.owner+" 负责选稿跟进":d.state==="selected"?"练习已完成 · 对客销售 "+d.owner:d.seller?"由你跟进客户":"对客销售 · "+d.owner}</p>
      ${d.review&&["offered","accepted"].includes(d.review.state)?h`<p>系统检查 ${day(d.review.next_check)}${d.review.level?" · "+d.review.level:""}</p>`:null}</section>
    </div>
    <div class="decision-due">${icon("time",17)} <b>${d.state==="selected"?"正式业务 · ":""}${d.replied_at?"我方首次回复已登记":"未登记首次回复"}</b>
      ${!d.replied_at?h`<p>${d.seller?"若尚未回复客户，由"+d.owner+"核对后跟进。":"业务联系由"+d.owner+"负责。"}${d.state==="selected"?"本次练习保留未登记。":""}</p>`:null}
      <p>${d.due_at?(d.overdue?"原定 ":"")+day(d.due_at)+" 前"+(d.replied_at?"履行承诺":"首次回复"):"暂无待处理回复"} · 上海</p>
      ${d.overdue?h`<p class="late">已到期 · ${d.owner} 立即跟进</p>`:null}
      ${d.next_check?h`<p>首回进度检查定于 ${day(d.next_check)}${d.reminder?" · "+d.reminder:""}，不代为回复。</p>`:null}</div>
    <a class="standard-link" href="/inquiries/${d.inquiry}#compare">打开询价详情 ${icon("chevron",16)}</a>
  </aside>`;
}

function tile(s,o){
  const draft=o.current||o.previous,trial=o.trial;
  return h`<article class="choice-tile">
    <div class="between"><span class="option-title"><strong>${o.label}</strong> ${o.supplier} <small>${o.code}</small></span>
     <b>预计 ${o.days} 天</b></div>
    <div class="cost-line"><div><small>每票采购成本 · USD</small><strong>${usd(o.cost)}</strong></div>
      <span class="routing">${o.transfer}</span></div>
    <p class="choice-conditions">${routeDuty(s.item,o)}</p>
    <small>供应商运价 ${day(o.valid_before)} 前有效，适用于 ${day(s.item.ready_at)} 备好的货（上海）</small>
    <div class="test-line"><span>${o.current?"本稿售价":draft?"若按旧售价试算":"尚未定价"}<b>${usd(draft?.sale)}</b></span>
      <span>预计毛利<b>${usd(trial?.profit)}</b></span></div>
    <p>${o.previous?h`上版毛利 ${usd(o.previous.profit)} · ${delta(trial.vs_prior)}`:"尚无历史售价"}</p>
    <div class="decision-row">${action("依据","basis","text",o.link,"file")}
      ${action((draft?"调整 ":"填写 ")+o.code+" 售价","edit","choose-price",o.link,"chevron")}</div></article>`;
}

function blocked(d,reported=[]){
  const covered=new Set(reported.map(c=>c.link));
  const left=d.options.filter(o=>!o.verified&&!covered.has(o.link));
  return left.length?h`<details class="omitted"><summary>另有 ${left.length} 份未纳入本次试算 · ${left.map(o=>o.code).join("、")}</summary>
    ${left.map(o=>h`<div><b>${o.code} · ${o.supplier}</b>
      <p>${o.issues.join("，")||"缺少本轮有效核价回执"}</p>${action("查看回价","basis","text",o.link)}</div>`)}</details>`:null;
}

function offers(s){
  const d=s.item,good=d.options.filter(o=>o.verified);
  return h`<div class="decision-lead">
    ${good.length?h`<div class="decision-kicker">${icon("check",16)} ${d.rate_work?"上次 · ":""}${d.checker} 已交回 · ${good.length} 份有效核价</div>`:null}
    <h1>${good.length?"确定内部售价":"核价依据需要更新"}</h1>
    <p>${s.editor?"请先核对这份运价，再决定整票卖多少钱。":
      good.length?"对照时效、中转条件和成本，先给一份方案定价。可另存备选，保存后再决定交哪一稿给同事。":"当前没有与本票条件一致的交回结果，请先复核最新依据。"}</p>
  </div>
  ${s.editor?editor(s):h`<div class="choice-grid">${good.map(o=>tile(s,o))}</div>`}
  ${good.length?h`<div class="decision-note">${icon("plane",18)}<span><b>${d.preference}</b>　${good.every(o=>["缺直飞证明","需要中转"].includes(o.transfer))?"现有方案均无法保证直飞。预计运输天数不能证明直达。":"请按各方案的航线依据核对，舱位和班期尚未确认。"}</span></div>`:null}
  ${blocked(d,s.pending&&d.seller?d.checks:[])}`;
}

function estimate(t){
  if(!t)return h`<small>填写有效售价可试算预计毛利。</small>`;
  return h`<div><span>预计毛利 · USD</span><strong>${usd(t.profit)}</strong></div>
    ${t.vs_prior!==null?h`<div><span>较改价前试算</span><b>${delta(t.vs_sale)}</b></div>
    <div><span>较上一版毛利</span><b>${delta(t.vs_prior)}</b></div>`:null}
    ${Number(t.profit)<=0?h`<div><b>${Number(t.profit)<0?"预计亏损":"毛利为零"}</b><span>请复核售价</span></div>`:null}`;
}

function editor(s){
  const w=s.editor,o=s.item.options.find(x=>x.link===w.link);
  return h`<section class="price-editor">
    <div class="between"><span class="option-title"><strong>${o.label}</strong> ${o.supplier} <small>${o.code}</small></span>
       ${action("核价依据","basis","text",o.link,"file")}</div>
    <p>每票采购成本 USD ${usd(o.cost)} · 预计 ${o.days} 天 · ${o.transfer}</p>
    <p class="price-guide">请填整票总价，包含运费和安检费，不填每公斤单价。每票售价减去采购成本就是预计毛利。金额由你根据授权决定。</p>
    <small>请看下方同步状态，显示已同步后才可换设备。确认保存后才形成内部稿，不会自动交给同事。</small>
    <form id="price-form">
      <div class="price-fields">${field("内部售价（USD）","sale",w.sale,"number",h`inputmode="decimal" step=".01" min=".01" max="9999999999.99"`)}
        ${field("内部有效截止 · 上海","valid_before",w.valid_before,"datetime-local",h`max="${o.valid_before.slice(0,16)}"`)}</div>
      <div data-estimate aria-live="polite">${estimate(s.trial)}</div>
      <label>保存理由<textarea name="reason" aria-label="保存理由" rows="4" maxlength="240" required>${w.reason}</textarea></label>
      <p data-synced aria-live="polite">${s.syncText}</p>
      <div class="decision-row">${action("放弃本次修改","discard","text")}
        <button class="primary" type="submit">预览保存 ${icon("chevron",16)}</button></div>
    </form></section>`;
}

function rateLead(s){
  const d=s.item,w=d.rate_work;
  const customer=customerTiming(d,{at:s.at},w.due_at);
  return h`${d.seller&&(customer.conflict||customer.late)?h`<div class="handoff-warning">
    <b>${d.owner}，不要等核价交回。 ${customer.kind}${customer.late?"已超时，原定 ":"截止 "}${customer.at}。</b>
    演练中不要联系真实客户。${replyLink(d)}</div>`:null}
    <div class="decision-kicker">${icon("time")} 本轮核价 · ${day(w.due_at)} ${w.late?"已到期":"前交回"}</div>
    <h1>${rateTitle(s)}</h1>
    ${d.delivery.gross_kg&&+d.delivery.gross_kg!==+d.gross_kg?h`<p>客户已改重 · 上轮毛重 ${+d.delivery.gross_kg} kg → 本轮 ${+d.gross_kg} kg。</p>`:null}
    <p>${w.state==="accepted"?w.owner+" 核对本轮运价，核齐后交回给 "+d.owner+"。":w.pending+" 接手前由 "+w.owner+" 跟进。接手后需核对成本、时效和直飞依据。"}${d.owner} 负责回复客户。上轮回执仅供核对。</p>
    ${d.seller&&s.desk.view?.working?h`<p>已保留你的私人编辑。核价结束后按最新依据继续。</p>`:null}
    <div class="decision-row"><a class="decision-proceed" href="/inquiries/${d.inquiry}#compare">办理核价协助</a>
    ${action("核对已交回内容","evidence","text")}${d.review?action("查看送选记录","history","text"):null}</div>`;
}

function body(s){
  const d=s.item,w=d.rate_work;
  if(needsAnswer(s))return blocked(d,d.checks);
  if(activeRate(d)&&!["offered","accepted"].includes(d.review?.state)){
    return h`<div class="decision-lead">${rateLead(s)}</div>`;
  }
  if(!d.seller&&w?.state==="returned"&&!["offered","accepted"].includes(d.review?.state)){
    return h`<div class="decision-lead"><h1>本轮核价已退回</h1><p>${w.reason} · ${d.owner} 继续跟进。</p>
      ${action("核对上轮回执","evidence")}</div>`;
  }
  if(s.item.review&&!s.editor&&!s.comparing)return handoff(s);
  if(!d.seller&&d.state==="hold")return h`<div class="decision-lead">
    <div class="decision-kicker">${icon("time")} 上次核价已交回 · 当前待复核</div>
    <h1>${pending(s)?"客户要求待核":"上次核价需复核"}</h1>
    <p>上次交回 ${d.checks.length} 份，当前有效 ${d.options.filter(o=>o.verified).length} 份。
      ${d.owner} 负责跟进。如需你再核，新的邀请会在这里显示。</p>${action("核对上轮回执","evidence")}</div>`;
  if(!d.seller)return h`<div class="decision-lead"><div class="decision-kicker">${icon("check")} 已交回</div>
    <h1>核价已交回${d.owner}</h1><p>你的核价工作已完成。由${d.owner}${d.delivery.commissioned?"核对你交回的售价":"确定售价"}并跟进客户。需要你选稿时，会收到另一份邀请。</p>${action("核对已交回内容","evidence")}</div>`;
  return d.delivery.commissioned||d.state==="priced"&&!s.editor&&!s.comparing?saved(s):offers(s);
}

export function taskLinks(tasks,actor){
  const label=t=>{
    const mine=t.pending_id===actor;
    if(t.kind==="help")return mine?"待我接手核价":t.pending_id?"核价待对方接手":"我负责核价";
    if(t.kind==="inquiry")return "待我接手询价";
    return mine?"待我接手选稿":t.pending_id?"送选待对方接手":"我负责选稿";
  };
  const url=t=>t.kind==="draft_review"?"/decisions/"+t.inquiry:"/inquiries/"+t.inquiry+(t.kind==="help"?"#compare":"");
  return tasks.map(t=>h`<a class="decision-task" href="${url(t)}"><b>${t.reference} · ${label(t)}</b> ${day(t.due_at)} ${t.late?"已到期":"前"}</a>`);
}

function navigation(s){
  const reviewing=["offered","accepted"].includes(s.item?.review?.state);
  const tasks=s.tasks.filter(t=>t.inquiry!==s.item?.inquiry||t.kind==="inquiry"||(reviewing&&t.kind==="help"));
  const more=s.items.filter(i=>i.inquiry!==s.item?.inquiry&&!tasks.some(t=>t.inquiry===i.inquiry));
  return tasks.length||more.length?h`<nav class="decision-nav" aria-label="其他工作">
    ${taskLinks(tasks,s.actor)}
    ${more.map(i=>h`<a href="/decisions/${i.inquiry}">${i.reference} · ${stateText[i.state]}</a>`)}</nav>`:"";
}

function render(s){
  const d=s.item;
  document.title=(d?d.reference+" · ":"")+"我的工作 · 港序";
  $("#app").innerHTML=h`<div class="decision-shell">${heading(s)}
    <main class="decision-work">
    <div data-work-menu aria-live="polite">${navigation(s)}</div>
    ${d?h`${summary(d)}${prepare.panel(s)}
      <div class="decision-layout"><div class="decision-main"><span class="watch-warning" role="status" data-wait-error></span><div data-next>${nextStep(s)}</div>${priorInput(s)}${body(s)}<div class="error" role="alert"></div></div>
      ${receipt(s)}</div>`:h`<section class="panel empty"><h2>暂无需要处理的定价事项</h2><a href="/inquiries/">查看客户询价</a></section>`}
    </main></div>`;
  prepare.mount(s,async run=>{
    if(run.result.action==="buy.method")return preview(s,"buy.method",run.result.data,"核对我的分工建议",
      impact=>h`<p>${impact.hit}</p><p>${impact.miss}</p><p>${impact.effect}</p><footer>${action("先不保存","cancel")}${action("确认保存建议","commit","primary")}</footer>`,{preparation:run.id});
    if(s.dirty||s.editor)return notify("请先保存或取消当前编辑。");
    window.location.assign("/inquiries/"+s.item.inquiry+"#compare");
  });
}

// Show only accepted versions backed by the corresponding, still visible mail.
async function origin(s){
  const history=await api("events",{kind:"inquiry",object:s.item.inquiry});
  if(s!==app)return;
  if(history.events.at(-1)?.version!==s.q.version)throw Error("询价已变化，请先刷新核对。");
  const links=new Map();
  function include(check,label){
    if(!check||!["accepted","corrected"].includes(check.decision))return;
    const doc=s.docs.find(m=>m.id===check.link&&m.sha===check.source&&m.version===check.link_version);
    if(!doc)return;
    if(!links.has(doc.id))links.set(doc.id,new Set());
    links.get(doc.id).add(label);
  }
  const now=s.q.checks.gross_kg;
  if(now)include(now,"本次核定 · "+Number(now.value)+" kg");
  for(const event of history.events.reverse()){
    const check=event.after.checks?.gross_kg;
    if(check&&check.link!==now?.link)include(check,"此前核定 · "+Number(check.value)+" kg");
  }
  include(s.q.checks.preference,"客户运输要求");
  modal("客户原件 · 重量与运输要求",h`<div class="weight-sources">
    ${!now||!links.has(now.link)?h`<p>当前毛重缺少可访问的核定原件，请重新核实。</p>`:null}
    ${[...links].map(([id,titles])=>h`<section><h3>${[...titles].join("　/　")}</h3>${original(s,id)}</section>`)}
    </div>`);
}

// Pin the displayed originals to the receipt, including supplements that were rejected.
async function proofs(s,checks){
  const item=s.item;
  const [mail,...trail]=await Promise.all([api("query",{topic:"mail",object:item.inquiry}),
    ...checks.map(c=>api("events",{kind:"rate_check",object:c.link}))]);
  if(s!==app||s.item!==item)throw Error("工作项已更新，请重新核对。");
  const sources=new Map();
  checks.forEach((c,i)=>{
    const r=trail[i].events.find(e=>e.receipt===c.receipt)?.after;
    if(r&&r.link===c.link&&r.binding===c.binding)sources.set(c.receipt,r);
  });
  return {item,docs:mail.rows,sources};
}

function documents(s,receipt){
  const r=s.sources.get(receipt);
  if(!r)return h`<p>当时的核价回执无法核实，请重新核对。</p>`;
  const show=(ref,title)=>{
    const doc=s.docs.find(m=>m.id===ref.link&&m.version===ref.link_version&&m.sha===ref.sha);
    return doc?h`<section><h3>${title} · v${doc.version}</h3>
      ${ref.verdict?h`<p>核价当时 · ${ref.verdict}</p>`:null}
      ${ref.verdict==="本批直飞补证相符"?h`<p>这份证明只说明该批次中途不经停、不中转。未确认舱位。</p>`:null}
      ${original(s,doc.id,ref.verdict?"直飞补证":"供应商运价")}<small>文件指纹 ${doc.sha.slice(0,12)}</small></section>`:
      h`<p class="handoff-warning">${title}当前不可核对，可能已撤回、版本变化或不可见。请重新核实。</p>`;
  };
  return h`${weightNote(r.billing)}${show(r,"采购原件")}${(r.transfer_sources||[]).map(ref=>show(ref,"补证"))}`;
}

async function originalDialog(s){
  const x=s.item.review.scope;
  const source=await proofs(s,[{...x,receipt:x.check_receipt}]);
  modal("当时核价依据",h`<div class="decision-proof">
    <b>${x.code} · 当时成本 USD ${x.cost}</b><small>核价回执 ${x.check_receipt}</small>
    ${documents(source,x.check_receipt)}</div>`);
}

function basisContent(s,o){
  return h`<div class="decision-proof">
    <h3>${o.supplier}　${o.transfer}</h3>
    ${o.verified?h`<p>每公斤 USD ${o.per_kg} × ${o.chargeable} kg + 每票安检 USD ${o.security}</p>
    <strong>合计 USD ${o.cost}</strong>　${s.item.checker} 已核
    <small>核价回执 ${o.receipt}</small>`:h`<p>${o.issues.join("，")||"本轮尚未核实"}</p>`}
    ${o.previous?h`<p>上一版基于 ${+o.previous.gross_kg} kg，采购成本 ${o.previous.cost}${s.item.seller?h`，售价 ${o.previous.sale}，预计毛利 ${o.previous.profit}`:null} 美元。</p>`:null}
    ${o.verified?documents(s,o.receipt):original(s,o.link)}</div>`;
}

function originals(s,c){
  const o=s.item.options.find(v=>v.link===c.link&&v.receipt===c.receipt);
  return h`<details class="rate-proof">
    <summary>${c.code} · ${o?.supplier||"交回时记录"} · USD ${c.cost}　原始回价</summary>
    ${o?basisContent(s,o):h`<p>仅供回查，此项已不符合当前核价依据。</p><small>核价回执 ${c.receipt}</small>${documents(s,c.receipt)}`}
  </details>`;
}

async function proofread(s){
  const d=s.item,x=d.review?.scope;
  if(!d.seller||d.state!=="selected"||!x)throw Error("请先核对最新选用结果。");
  const data=await api("board",{inquiry:d.inquiry});
  if(app!==s||s.item!==d)return;
  if(data.actor!==s.actor||!data.item?.seller)return window.location.reload();
  const live=data.item.review;
  if(data.item.state!=="selected"||live?.receipt!==d.review.receipt){
    install(s,data);
    throw Error("本票或选用结果已变，请重新核对。");
  }
  const {rows}=await api("query",{topic:"drafts",object:d.inquiry});
  if(app!==s||s.item!==d)return;
  const draft=rows.find(v=>v.id===x.draft&&v.link===x.link&&v.sequence===x.sequence&&
    v.inquiry===d.inquiry&&v.current&&v.selected&&v.binding===x.binding);
  if(!draft?.customer_text)throw Error("当前无法核实这份已选稿，请刷新核对原件和有效期。");
  modal("校对客户版草稿",h`<div class="decision-proof">${ticketLine(data.item,x)}
    <p class="preview-purpose">仅供内部校对，请核对总价、服务范围与未定条件。此处不会发送，也不会登记客户已收到回复。</p>
    <pre class="wrap customer-copy">${draft.customer_text}</pre>
    <p>${data.item.owner} 负责${data.item.replied_at?"跟进已登记的回复":"跟进首次回复"}${data.item.due_at?" · "+(data.item.overdue?"原定 ":"截止 ")+day(data.item.due_at)+" 上海":""}。这里仅校对，不改变回复记录。</p>
    <p>正式对客前还需核实审批、付款条件、具体航班和舱位。演练到内部选用为止，不要联系真实客户。</p>
    <footer>${replyLink(data.item)}${action("返回本票","cancel")}</footer></div>`);
}

function previewContent(s,impact){
  const o=s.item.options.find(x=>x.link===s.editor.link);
  return h`${ticketLine(s.item,impact)}${draftSummary(o,impact,false,false)}
    ${impact.prior_sale!=null?h`<p>与上版相比 · 每票售价 USD ${usd(impact.prior_sale)} → ${usd(impact.sale)}，${delta(impact.delta.sale)}。预计毛利${delta(impact.delta.profit)}。</p>`:null}
    <p>供应商运价 ${day(impact.rate_until)} 前有效 · 货好时间 ${day(s.item.ready_at)}（上海）</p>
    <p>${routeDuty(s.item,impact)}</p>
    ${impact.notice?h`<p class="handoff-warning">${impact.notice}</p>`:null}<p>仅保存这一稿，不会交办、选用或对外发送。</p>
    <p>保存理由　${s.editor.reason}</p><small>送选后，这条理由随正式稿提供给指定同事。</small><footer>${action("返回修改","cancel")}
      ${action("确认保存"+o.label+"稿","commit","primary","","check")}</footer>`;
}

function error(s,e){
  if(app!==s)return;
  dismissNotice();
  if([401,403].includes(e.status))return s.fail(e);
  if(e.status===409&&s.editor){
    s.conflict=true;syncStatus(s,"编辑或业务依据已变化 · 本机输入已保留，本次未保存。");
    $("[data-synced]")?.insertAdjacentHTML("beforeend",action("对照最新内容","inspect","text"));
  }
  const out=$("#sheet[open] .error")||$(".decision-main .error");
  if(out){out.textContent=e instanceof TypeError?"连接中断，请核对网络后重试。":e.message;out.scrollIntoView({block:"nearest"});}
  else notify(e.message);
}

const synced="本人编辑已同步 · 未保存为新稿，未送选";
function syncStatus(s,note){
  s.syncText=note;
  const el=$("[data-synced]");
  if(el&&s===app)el.textContent=note;
}
function synchronize(s,discard=false){
  clearTimeout(s.debounce);
  const run=async()=>{
    if(app!==s||!s.editor||s.paused)return;
    const w=discard?null:{...s.editor};
    const rev=s.generation;
    if(!discard&&!s.dirty)return;
    try{
      const result=await api("sync",{inquiry:s.item.inquiry,basis:s.desk.basis,revision:s.desk.revision,
        view:{tab:"summary",working:w,link:w?.link||null}});
      if(app!==s||s.paused)return;
      Object.assign(s.desk,result);
      delete s.desk.prior_edit;
      if(s.generation!==rev)return;
      s.dirty=false;
      syncStatus(s,synced);
      s.trial=result.trial;
      if($("[data-estimate]"))$("[data-estimate]").innerHTML=estimate(s.trial);
      const out=$(".decision-main .error");
      if(out)out.textContent="";
    }catch(e){
      if(s.generation!==rev||app!==s)return;
      syncStatus(s,e.status===409?"另一端或核价依据已变化，原输入保留在此设备。请核对后刷新。":"仅此设备有修改 · 未同步，保留本页输入");
      if(!e.status&&$("[data-synced]"))$("[data-synced]").insertAdjacentHTML("beforeend",action("重试同步","retry","text","","sync"));
      throw e;
    }
  };
  s.queue=s.queue.then(run,run);
  return s.queue;
}

async function previewSave(s,f){
  if(f.elements.sale.readOnly)return;
  const values=Object.fromEntries(new FormData(f));
  const edit=s.generation;
  if(s.conflict)return refused(s,Error("本票或其他设备的手改已变化。"),true);
  if(!f.reportValidity())return;
  await synchronize(s);
  if(app!==s||s.dirty||edit!==s.generation)return;
  const data={id:s.item.inquiry,version:s.item.version,link:s.editor.link,edit_revision:s.desk.revision,
    ...values,valid_before:values.valid_before+":00+08:00"};
  await preview(s,"draft.save",data,"确认内部售价",impact=>previewContent(s,impact));
}
async function preview(s,name,data,title,view,origin=prepare.binding(s,name,data,$("#handoff-form"))){
  const p=await api("actions/"+name+"/preview",{data,...origin});
  if(s!==app||s.dirty||s.paused&&["draft.submit","draft.save"].includes(name)||data.edit_revision&&data.edit_revision!==s.desk.revision)return;
  s.staged={name,impact:p.impact,body:{key:crypto.randomUUID(),data,...origin,ticket:p.ticket}};
  modal(title,view(p.impact));
}

async function refused(s,e,editing){
  dismissNotice();
  s.staged=null;
  if(editing){
    s.conflict=true;
    syncStatus(s,"此处为本机旧输入 · 本次未保存，请与最新内容核对。");
    $("[data-synced]")?.insertAdjacentHTML("beforeend",action("对照最新内容","inspect","text"));
  }
  const data=await api("board",{inquiry:s.item.inquiry});
  if(s!==app)return;
  if(data.actor!==s.me.id)return window.location.reload();
  if(!editing){
    install(s,data);
    modal("本次未办理",h`<p role="alert">${e.message}</p><p>已重新读取工作进度，请以当前责任和回执为准。</p>
      <footer>${action("查看当前进度","cancel","primary")}</footer>`);
    return;
  }
  const o=data.item.options.find(v=>v.link===s.editor.link);
  const edit=data.desk.view?.working;
  const other=data.item.options.find(v=>v.link===edit?.link);
  const current=edit||o?.current;
  const kind=edit?"最新私人编辑":current?"最新内部稿":"最新状态";
  const label=(code,w)=>h`<b>${code}　USD ${usd(w.sale)}</b><small>${w.valid_before?.slice(0,16).replace("T"," ")} · 上海</small>${w.reason?h`<p>${w.reason}</p>`:null}`;
  modal("本次未保存",h`<p role="alert">${e.message} 没有覆盖其他设备的内容，也没有送选。</p>
    <div class="price-fields resolve-change"><div><span>本机输入</span>${label(o?.code,s.editor)}</div>
      <div><span>${kind}</span>${current?label(other?.code||o?.code,current):stateText[data.item.state]}</div></div>
    <p>使用最新内容会替换本机输入。你也可以先返回，保留本页作对照。</p>
    <footer>${action("保留本机对照","cancel")}${action("使用最新内容","readCurrent","primary")}</footer>`);
}

async function commit(s){
  const staged=s.staged;
  if(!staged)return;
  const reason=$("[name=pick_reason]")?.value.trim();
  if(staged.name==="buy.select"&&reason!==undefined&&reason!==staged.body.data.reason){
    if(!reason)throw Error("请写明选用理由。");
    return preview(s,...respond(s,"pick",reason));
  }
  let r;
  staged.sent=true;
  try{r=await api("actions/"+staged.name+"/commit",staged.body);}
  catch(e){
    if(e.status===409||e.status===403)return refused(s,e,staged.name==="draft.save");
    if(!e.status||e.status>=500){
      if(app===s)modal("等待核实本次结果",h`<p>没有收到完整回执。请核实原请求，系统会用同一请求号查询或重试，最多生效一次。</p>
        <footer>${action("核实原请求","commit","primary")}</footer>`);
      return;
    }
    throw e;
  }
  if(app!==s)return;
  s.staged=null;
  s.editor=null;
  s.comparing=false;
  s.dirty=false;
  $("#sheet").close();
  $("#sheet").replaceChildren();
  const response={accept:"已接手，请核对指定稿",decline:"已拒绝接手，交还销售",return:"已退回补充",recall:"已收回，未选用"};
  const savedOffer=staged.impact;
  const label={"draft.save":"已保存内部稿 · "+savedOffer.code+" 第 "+savedOffer.sequence+" 版，未送选","draft.submit":"已发出选稿邀请，等待接手","buy.select":"已内部选用，未对客报价"}[r.action]||response[staged.body.data.decision]||"已记录交接";
  notify(label,r.receipt);
  await reload(s,true);
}

function install(s,data){
  Object.assign(s,data);
  s.paused=false;
  s.conflict=false;
  if(data.item)history.replaceState({},"","/decisions/"+data.item.inquiry);
  const working=s.desk?.view?.working;
  s.editor=editable(s.item)&&s.item.options.some(o=>o.verified&&o.link===working?.link)?working:null;
  s.trial=s.desk?.trial;
  s.syncText=s.editor?synced:"";
  s.dirty=false;
  render(s);
}

function unavailable(s){
  stop();
  dismissNotice();
  $("#sheet").close();
  $("#sheet").replaceChildren();
  document.title="工作已变更 · 港序";
  $("#app").innerHTML=h`<div class="decision-shell">${heading({me:s.me})}
    <main class="decision-work"><section class="panel space" data-access-ended role="status">
      <h1>这项工作已不在你的办理范围</h1>
      <p>已收起原来的资料。请查看当前分给你的工作。</p>
      <a href="/">回到我的工作</a>
    </section></main></div>`;
}
async function reload(s,reveal=false){
  const mine=++epoch;
  const id=location.pathname.startsWith("/decisions/")?location.pathname.split("/")[2]:"";
  let data;
  try{data=await api("board",id?{inquiry:id}:{});}
  catch(e){
    if(app!==s||epoch!==mine)return;
    if(e.status===404)return unavailable(s);
    throw e;
  }
  if(app!==s||epoch!==mine)return;
  install(s,data);
  // Only a user-requested transition may move the viewport. Background updates never do.
  if(reveal)window.scrollTo({top:0,behavior:"instant"});
}

// Keep a waiting person informed. Never replace a form, a pending confirmation or an open source.
function canWatch(s){
  return app===s&&!document.hidden&&!s.dirty&&!s.conflict&&
    !$("#sheet[open]")&&!$(".decision-main details[open]:not([data-compare-rates])");
}
function showRemote(s,data){
  const d=data.item,r=d.review;
  if(data.desk.revision===s.desk.revision&&data.desk.basis===s.desk.basis&&
     JSON.stringify(d)===JSON.stringify(s.item))return;
  const progress={offered:"已送选，"+r?.reviewer+"待接手",accepted:r?.reviewer+"正在选稿",
    selected:r?.reviewer+"已内部选用",sentback:"本次已退回销售",stale:"送选依据已变化"};
  const note=(progress[d.state]||(d.state==="priced"&&!data.desk.view?.working?
    "另一端已保存内部稿":"另一端或业务依据已变化"))+" · 这里保留本机输入。";
  const blocked=pending(data)||activeRate(d)||!d.options.some(o=>o.verified&&o.link===s.editor.link);
  const form=$("#price-form");
  if(form.elements.sale.readOnly||blocked||(r&&r.receipt!==s.item.review?.receipt)){
    // Preserve the local values for comparison but retire the actions on this stale form.
    for(const input of form.querySelectorAll("input,textarea"))input.readOnly=true;
    $(".decision-row",form)?.remove();
    const title=pending(data)?"客户要求待核":activeRate(d)?rateTitle(data):progress[d.state]||stateText[d.state];
    $("[data-next]").innerHTML=nextStep(data)||"";
    $(".decision-lead").innerHTML=activeRate(d)?rateLead(data):h`<div class="decision-kicker">${r?h`${r.scope.code} 第 ${r.scope.sequence} 版 · `:null}最新进度</div>
      <h1>${title}</h1>
      <p>下方仅保留本机原输入供对照。请打开最新进度核对依据和责任。</p>`;
    $("[data-estimate]",form)?.replaceChildren();
    $(".decision-status").outerHTML=receipt(data);
    form.querySelector("[data-synced]").innerHTML=h`<span>${title}</span>
      ${action("查看最新进度","readCurrent","primary","","sync")}`;
  }else if(s.syncText!==note){
    syncStatus(s,note);
    $("[data-synced]")?.insertAdjacentHTML("beforeend",action("查看最新进度","readCurrent","text","","sync"));
  }
}
async function watch(s){
  clearTimeout(timer);
  const mine=epoch,edit=s.generation;
  try{
    if(!canWatch(s))return;
    const data=await api("board",s.item?{inquiry:s.item.inquiry}:{});
    if(epoch!==mine||edit!==s.generation||!canWatch(s))return;
    if(data.actor!==s.me.id)return window.location.reload();
    if(!s.item){
      if(data.item||JSON.stringify(data.tasks)!==JSON.stringify(s.tasks))install(s,data);
      return;
    }
    if(data.item.seller!==s.item.seller)return window.location.reload();
    if(JSON.stringify([data.items,data.tasks])!==JSON.stringify([s.items,s.tasks])){
      s.items=data.items;s.tasks=data.tasks;
      $("[data-work-menu]").innerHTML=navigation(s);
    }
    if(s.paused&&data.item.version<s.paused)return;
    const changed=s.paused||pending(data)!==pending(s)||JSON.stringify(data.item)!==JSON.stringify(s.item)||data.desk.revision!==s.desk.revision||
      data.desk.basis!==s.desk.basis;
    if(s.editor)showRemote(s,data);
    else if(changed){
      dismissNotice();
      // A read-only price comparison must not freeze the other person's handoff.
      const opened=$("[data-compare-rates][open]");
      const focus=opened?.contains(document.activeElement);
      const link=focus&&document.activeElement.dataset.value;
      if(!editable(data.item))s.comparing=false;
      install(s,data);
      const same=opened&&$("[data-compare-rates]");
      if(same){
        same.open=true;
        if(focus){
          const target=link&&Array.from(same.querySelectorAll("button")).find(b=>b.dataset.value===link);
          (target||$("summary",same)).focus({preventScroll:true});
        }
      }else if(focus){
        const title=$(".decision-main h1");
        if(title){title.tabIndex=-1;title.focus({preventScroll:true});}
      }
    }
    s.at=data.at;
    const clock=$(".decision-bread>div:last-child span");
    if(clock)clock.textContent="上海　"+day(s.at);
    if($("[data-wait-error]"))$("[data-wait-error]").textContent="";
  }catch(e){
    if(s!==app||epoch!==mine)return;
    if(e.status===404)return unavailable(s);
    if([401,403].includes(e.status))return s.fail(e);
    const el=$("[data-wait-error]");
    if(el)el.textContent="无法核对最新进度，当前显示上次结果。请刷新。";
  }finally{
    if(app===s)timer=setTimeout(()=>watch(s),2400);
  }
}

async function choose(s,key,id){
  const d=s.item,o=d?.options.find(x=>x.link===id);
  switch(key){
    case "inspect":return refused(s,Error("本票或其他设备的手改已变化。"),true);
    case "readCurrent":s.comparing=false;await reload(s,true);$("#sheet").close();return;
    case "retry":return synchronize(s);
    case "history":return trail(d);
    case "proofread":return proofread(s);
    case "original":return originalDialog(s);
    case "send":case "decline":case "return":case "recall":return request(s,key,o);
    case "accept":case "pick":return preview(s,...respond(s,key));
    case "revise":s.staged=null;return s.revise();
    case "basis":{
      if(!o)throw Error("本轮回价已变化，请刷新核对。");
      const refs=d.checks.filter(c=>c.link===id&&c.receipt===o.receipt);
      return modal(o.code+" · 核价依据",basisContent(await proofs(s,refs),o));
    }
    case "origin":return origin(s);
    case "evidence":{
      const source=await proofs(s,d.checks);
      return modal("核价交回 · "+d.checker,h`<div class="decision-proof">
       <p>${day(d.checked_at)}　当前计费条件按本票最新确认结果判断。</p>
       ${returnFacts(d.checks,d.options,d.delivery.gross_kg)}
       ${d.delivery.reason?h`<p>核价人交回说明 · ${d.delivery.reason}</p>`:null}
       ${d.checks.map(c=>originals(source,c))}
       <small>交回回执 ${d.receipt}</small></div>`);
    }
    case "recover":{
      const w=s.desk.prior_edit;
      if(!w||w.link!==id||!o?.verified||!editable(d)||pending(s))return;
      s.editor={...w,valid_before:""};
      s.trial=null;
      s.dirty=true;
      s.syncText="请重新核对有效期";
      delete s.desk.prior_edit;
      render(s);
      $("#price-form [name=valid_before]").focus();
      return synchronize(s);
    }
    case "edit":{
      const old=o.current||o.previous;
      s.editor={link:id,sale:old?.sale||"",valid_before:old?.valid_before>s.at&&old.valid_before<=o.valid_before?
        old.valid_before.slice(0,16):o.valid_before.slice(0,16),reason:old?"按本轮已核成本和预计时效调整内部售价":"按本轮已核成本和预计时效制定内部售价"};
      s.trial=o.current?{profit:o.current.profit,vs_sale:"0",vs_prior:"0"}:o.trial;
      s.syncText=old?"沿用上版数据供试算 · 尚未保存":"请输入内部售价 · 尚未保存";
      s.dirty=true;
      render(s);
      $("#price-form [name=sale]").focus();$("#price-form [name=sale]").select();
      return;
    }
    case "discard":
      const form=$("#price-form");
      if(form)form.inert=true;
      try{if(s.desk.view?.working||s.dirty&&!s.desk.prior_edit)await synchronize(s,true);}finally{if(form)form.inert=false;}
      if(s===app){s.editor=null;s.dirty=false;s.comparing=false;render(s);}
      return;
    case "compare":s.comparing=true;render(s);return;
    case "cancel":s.staged=null;$("#sheet").close();return;
    case "commit":return commit(s);
    case "refresh":{
      if(s.dirty&&!confirm("此设备有未同步的内容，放弃本地输入并读取最新结果？"))return;
      clearTimeout(s.debounce);
      await s.queue.catch(()=>{});
      return reload(s);
    }
  }
}

// A personal notice can arrive before the board refresh, even under a modal.
function pauseSales(s,notice){
  if(!s.item.seller||s.paused||pending(s)||notice.source_version<s.item.version)return;
  s.paused=notice.source_version;
  s.generation++;
  clearTimeout(s.debounce);
  dismissNotice();
  const warning=h`<section class="handoff-warning" role="alert"><b>${s.item.reference} 有客户补件，旧稿暂停使用</b>
    <p>请先核对新资料。原输入仅供对照，不会自动提交。</p>
    ${s.dirty?h`<a class="decision-link" href="${notice.path}" target="_blank" rel="noopener">保留本页，在新页核对补件</a>`:
      h`<a class="decision-link" href="${notice.path}">打开本票补件</a>`}</section>`;
  const main=$(".decision-main"),editor=$("#price-form");
  if(editor){
    for(const field of editor.querySelectorAll("input,textarea"))field.readOnly=true;
    $(".decision-row",editor)?.remove();
    $("[data-estimate]",editor)?.replaceChildren();
    $("[data-synced]",editor).textContent=s.dirty?"同步状态未确认，请保留本页。原输入只供对照，先核对补件。":"旧稿已暂停。原输入只供对照，先核对补件。";
    $("[data-next]",main).innerHTML=warning;
    $(".decision-lead",main)?.replaceChildren();
  }else{
    main.innerHTML=h`<div data-next>${warning}</div><span data-wait-error role="status"></span><div class="error"></div>`;
  }
  $(".decision-status").textContent=s.item.owner+" 跟进客户。核价与选稿依据待复核。";
  const panel=$(".internal-assist");
  if(panel)panel.hidden=true;
  const sheet=$("#sheet[open]");
  if(!sheet||s.staged?.sent)return;
  const form=$('#handoff-form[data-step=send]',sheet);
  if(!form&&!["draft.submit","draft.save"].includes(s.staged?.name))return;
  s.staged=null;
  $("footer",sheet).innerHTML=h`<strong role="alert">客户补件待核对，本次确认已暂停。</strong>
    ${action("返回本票","cancel","primary")}`;
  $("[data-choice=cancel]",sheet).focus();
}

export async function open(me,fail){
  stop();
  const s=app={me,fail,events:new AbortController(),queue:Promise.resolve(),generation:0};
  const opts={signal:s.events.signal};
  document.addEventListener("work-refreshed",event=>{
    if(s!==app||!s.item)return;
    if(!event.detail.decisions.includes(s.item.inquiry))return unavailable(s);
    const change=event.detail.items.find(i=>i.key===s.item.inquiry&&i.source_version);
    if(change)pauseSales(s,change);
  },opts);
  document.addEventListener("input",event=>{
    if(event.target.name==="pick_reason"&&s.staged?.name==="buy.select"){
      const changed=event.target.value.trim()!==s.staged.body.data.reason;
      $('#sheet [data-choice=commit]').textContent=changed?"重新预览选用":"确认内部选用";
      return;
    }
    if(!event.target.closest("#price-form"))return;
    const f=event.target.form;
    Object.assign(s.editor,Object.fromEntries(new FormData(f)));
    $("[data-prior]")?.remove();
    dismissNotice();
    s.dirty=true;s.generation++;
    clearTimeout(s.debounce);
    syncStatus(s,"正在同步本人编辑…");
    $("[data-estimate]").innerHTML=h`<small>正在核算…</small>`;
    s.debounce=setTimeout(()=>synchronize(s).catch(e=>error(s,e)),300);
  },opts);
  document.addEventListener("submit",async event=>{
    const f=event.target;
    if(!["price-form","handoff-form"].includes(f.id))return;
    event.preventDefault();
    const b=f.querySelector('[type="submit"]');
    if(!b||b.disabled||s.paused&&(f.id==="price-form"||f.dataset.step==="send"))return;
    b.disabled=true;
    try{
      if(f.id==="handoff-form")await preview(s,...submitRequest(s,f));
      else await previewSave(s,f);
    }catch(e){error(s,e);}finally{b.disabled=false;}
  },opts);
  document.addEventListener("click",async event=>{
    const b=event.target.closest("button[data-choice]");
    if(!b||b.disabled)return;
    dismissNotice();
    b.disabled=true;
    const caption=b.dataset.choice==="proofread"?[...b.childNodes]:null;
    if(caption)b.textContent="正在核对选用版本…";
    try{await choose(s,b.dataset.choice,b.dataset.value);}catch(e){error(s,e);}finally{
      if(caption)b.replaceChildren(...caption);
      b.disabled=false;
    }
  },opts);
  window.addEventListener("beforeunload",e=>{if(s.dirty){e.preventDefault();e.returnValue="";}},opts);
  document.addEventListener("visibilitychange",()=>{if(!document.hidden)watch(s);},opts);
  await reload(s);
  if(s===app)timer=setTimeout(()=>watch(s),2400);
}
