// SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
import {api,h,button,field,pick,roles,stamp,modal,facts,suggestedTime} from "./ui.js";

const steps={accept:"接手核价",decline:"退回请求",return:"交回核价结果",release:"说明原因并退回"};
const states={accepted:"已接手",offered:"待接",returned:"已退回",done:"已交回"};
const open=row=>["accepted","offered"].includes(row.state);
function progress(s,row){
  const c=s.coverage;
  if(!c)return null;
  const mine=row.owner_id===s.me.id;
  const waiting=s.rates.filter(r=>r.eligible&&(!r.checked||c.recheck.includes(r.link)));
  const excluded=s.rates.filter(r=>!r.eligible&&!r.transfer_pending);
  const note=c.complete?"请核对回执后交回。":!c.total?"尚无可交回的有效方案。":
    c.missing.length?"待关联 "+c.missing.join("、"):c.pending.length?"待补证 "+c.pending.join("、"):
    waiting.length?"待核 "+waiting.map(r=>r.code).join("、"):"范围或依据有变化，请核实或退回。";
  return h`<div class="rate-coverage">
    <b>${c.total?"已核 "+c.done+"/"+c.total:"范围待核"} · ${row.owner} 负责交回</b>
    ${mine?h`<span>${note}</span>`:null}
    ${mine&&(c.missing.length||c.pending.length)?button("关联待核原件","evidence-form","","mail.link","file"):null}
    ${c.checks.map(v=>h`<small>${v.code} · ${v.reconfirm?"交回时需复核本人原回执":"本轮已核"} · ${v.receipt.slice(0,8)}</small>`)}
    ${excluded.map(r=>h`<small>${r.code} 未列入 · ${r.issues.join("、")}</small>`)}
  </div>`;
}

export function handoff(s){
  const row=s.help.find(open);
  const canAsk=s.can_request;
  const incomplete=s.coverage?.total&&!s.coverage.complete;
  const stale=r=>r.basis!==s.q.basis||s.q.holds.length>0||
    r.checks.some(c=>!s.rates.some(x=>x.link===c.link&&x.checked&&x.binding===c.binding));
  const actions=row&&s.me.actions.includes("buy.respond")?
    row.state==="offered"&&row.pending_id===s.me.id?stale(row)?["decline"]:["accept","decline"]:
    row.state==="accepted"&&row.owner_id===s.me.id?stale(row)||incomplete?["release"]:["return","release"]:[]:[];
  const selected=s.rates.find(x=>x.choice_version);
  if(!canAsk&&!s.help.length&&!selected)return null;
  const lines=s.help.map(r=>h`<div class="help-row">
      <span>核价 · ${r.owner}　${states[r.state]} ${r.pending} · ${stamp(r.due_at,true)} 前</span>
      ${stale(r)?h`<strong>${open(r)?"核价依据已变，请退回后由对客主责重新安排。":"历史协助 · 原结果不能沿用，请按当前依据核实。"}</strong>`:null}
      ${r===row?h`<small>${r.requester} 提请 · ${r.note||r.scope.requirement} · 复查 ${stamp(r.next_check,true)}</small>`:null}
      ${r===row&&!stale(r)?progress(s,r):null}
      ${r.state==="returned"?h`<small>${r.reason} · ${r.scope.checked_count!=null?"退回时已核 "+r.scope.checked_count+" 份，未正式交回。":""}退回后由对客主责跟进。</small>`:null}
      ${r===row?actions.map(k=>button(steps[k],"help",["accept","return"].includes(k)&&s.coverage?.total!==0?"primary":"",k)):null}
      ${button("协助履历","chain","text","help/"+r.id)}
      ${r.checks.map(c=>h`<small>${c.code} · USD ${c.cost} · 核价回执 ${c.receipt.slice(0,8)}</small>`)}
    </div>`);
  return h`<section class="panel handoff"><div class="between"><b>对客跟进 · ${s.q.owner}</b>
    ${canAsk?button("请同事核价","help","","request","people"):null}
    ${selected?button("选用与依据","chain","text","selection","stack"):null}</div>
    ${lines[0]}
    ${lines.length>1?h`<details class="past-rates"><summary>此前的核价协助 · ${lines.length-1} 次</summary>${lines.slice(1)}</details>`:null}
  </section>`;
}

export function form(s,step){
  const request=step==="request", row=s.help.find(open);
  const choices=s.me.members.filter(m=>m.id!==s.me.id&&["buy","lead"].includes(m.role))
    .map(m=>[m.id,m.name+" · "+roles[m.role]]);
  const deadline=s.q.promise_due||s.q.due_at;
  const due=suggestedTime(s.me.at,30,deadline);
  modal(request?"请同事核价":steps[step],h`<form data-help="${step}">
    <p class="hint">${s.q.reference} · 对客主责仍为 ${s.q.owner}。只核对已有运价，不联系供应商。</p>
    ${request?h`${pick("请谁核价","to",choices)}
      ${field("交回时间（上海时间）","due_at",due,"datetime-local")}<small>可调整。客户期限 ${stamp(deadline,true)} 不变，接手前仍由你负责。</small>`:
      h`<p>${row.requester} 提请 · ${stamp(row.due_at,true)} 之前交回</p>`}
    ${field("办理原因","reason",request?"核对本票可用运价、时效和附加费，按当前依据交回。":"")}<footer><button class="primary">预览变化</button></footer>
    </form>`);
}
export function params(s,f){
  const decision=f.dataset.help;
  const {reason,to,due_at}=Object.fromEntries(new FormData(f));
  if(decision==="request")return ["buy.request",{id:s.q.id,version:s.q.version,reason,to:Number(to),due_at:due_at+":00+08:00"}];
  const {id,version}=s.help.find(open);
  return ["buy.respond",{id,version,reason,decision}];
}
export function preview(p){
  const r=p.impact, scope=r.scope||r.before.scope;
  return facts([["本票",scope.reference],["对客主责",r.contact_owner],["核价",r.to||r.effect],
    ["范围",scope.requirement],["期限",stamp(r.due_at||r.before.due_at,true)],
    ...(r.missing?.length?[["待关联",r.missing.join("、")]]:[]),
    ...(r.held||[]).map(k=>[k.code,"保留核价 "+k.receipt.slice(0,8)+"，不计作交齐"]),
    ...(r.checks||[]).map(k=>[k.code,"USD "+k.cost+" · "+(k.reconfirm?"复核本人原回执 ":"核价回执 ")+k.receipt.slice(0,8)])]);
}
export async function trace(s,id){
  const [kind,object=s.q.id]=id.split("/");
  const {events}=await api("events",{kind,object});
  modal("内部办理履历",h`${events.reverse().map(e=>{
    const x=e.after, r=s.rates.find(r=>r.link===x.link);
    const d=s.drafts.find(d=>d.id===x.draft);
    return h`<section class="trail-section">
      <b>${x.code||x.reference} · ${e.actor} · ${stamp(e.at,true)}</b>
      <p>${e.reason} · 回执 ${e.receipt.slice(0,8)}</p>
      ${kind==="help"?h`<p>${states[x.state]} · ${x.owner} ${x.pending}</p>`:h`
        <p>${x.chargeable} kg · USD ${x.cost} · 询价 v${x.version} · ${x.binding===r?.binding?"当前依据":"历史依据"}</p>
        ${d?button("核对内部稿 v"+d.sequence,"see-draft","text",d.id):null}
        ${r?button("运价原件","proof","text",r.link):null}
        ${x.requirement?button("客户要求","proof","text",x.requirement):null}
        ${kind==="selection"?button("核价履历","chain","text","rate_check/"+x.link):null}`}
    </section>`;
  })}`);
}
