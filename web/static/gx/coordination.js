// SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
import {api,h,button,field,reasonInput,pick,roles,stamp,modal,facts,suggestedTime} from "./ui.js";

// A missing itemised amount says nothing about inclusion in a bundled price.
export function rateIssue(label){
  return label==="缺安检费"?"缺安检费明细，是否已含待核":label;
}

export function customerTiming(q,me,returnAt){
  const due=q.promise_due||q.due_at;
  const late=Date.parse(due)<=Date.parse(me.at);
  return {at:stamp(due,true),kind:q.replied_at?"承诺反馈":"首次回复",late,
    conflict:!late&&Date.parse(returnAt)>=Date.parse(due)};
}
export function replyMargin(due,returnAt,kind){
  const gap=Date.parse(due)-Date.parse(returnAt);
  if(!(gap>0))return "";
  const left=gap<60000?"不足 1 分钟":gap<120000?"只剩 1 分钟":"约剩 "+Math.floor(gap/60000)+" 分钟";
  return kind+"截止 "+stamp(due,true)+"（上海），按时交回后"+left+"。";
}
const steps={accept:"接手核价",decline:"退回请求",return:"交回核价结果",release:"说明原因并退回"};
const states={accepted:"已接手",offered:"待接",returned:"已退回",done:"已交回"};
const open=row=>["accepted","offered"].includes(row.state);
const supplementText=c=>c.matches?"件数、毛重和体积相符，关联后仍须核价。":"货量与本票不符，不能据此认定直飞或更改客户要求。";
function supplementScope(c){
  return h`<p>适用批次 · ${c.boxes} 箱 · ${c.kg} kg · ${c.cbm} m³</p>
    <small>原信说明该批次中途不经停、不中转。费用、服务时段与有效期不变。${c.unreserved?"供应商明确未留舱。":"未确认舱位。"}</small>`;
}
// A proof is a reply to one specific offer. Two offers may carry the same vendor code.
export function proofNote(s,rate=null){
  const pending=s.supplements.filter(p=>!rate||p.parent_link===rate.link);
  if(!pending.length)return;
  return pending.map(p=>h`<div class="proof-choice">
    <b>${p.code} ${p.matches?"有直飞补证待核":"补证货量与本票不符"}</b>
    <p>${p.matches?"先查看原件，确认适用再关联。关联后要重核本方案，费用只算一次。":"证明限于 "+p.boxes+" 箱、"+Number(p.kg)+" kg、"+Number(p.cbm)+" m³，不能用来确认本票直飞。"}</p>
    ${p.matches?button(rate?"查看这份直飞证明":"查看 "+p.code+" 直飞证明","candidate","",p.filename,"file"):null}
  </div>`);
}

function candidates(s){
  const list=s.candidates;
  if(!list.length&&!s.supplements.length)return;
  return h`<div class="batch" aria-label="获准的现有运价">
    <strong>${list.some(c=>c.required)?"哪些供应商回价要用于本票？":s.supplements.length?"补充证明适用于这票吗？":"本次未采用的回价"}</strong><small>${list.some(c=>c.required)?"关联后还要核对费用。":""}${s.supplements.length?"补证只说明适用条件，不单独计价。":""}</small>
    ${s.supplements.map(c=>h`<div class="batch-rate supplement">
      <div><b>${c.code} · ${c.matches?"直飞补证待核":"直飞证明不适用，原费用另核"}</b>${supplementScope(c)}<p class="${c.matches?"":"late"}">${supplementText(c)}</p>
        <small>${c.subject} · ${stamp(c.received_at,true)}${c.matches?" · 核对后可预览关联":""}</small></div>
      ${button("核对 "+c.code+" 补证","candidate",c.matches?"primary":"",c.filename,"file")}
    </div>`)}
    ${list.map(c=>h`<div class="batch-rate">
      <div><b>${c.supplier} · ${c.code}</b>
        ${c.required?h`<p>${c.transfer_pending||c.transfer} · ${c.days?c.days+" 天":"时效待核"} · ${stamp(c.valid_before,true)} 前接受运价</p>
          <small>每计费公斤 USD ${c.per_kg}，安检费 USD ${c.security} / 票</small>`:
          h`<p class="late">未列入 · ${rateIssue(c.issues[0])||"适用范围待核"}</p>${c.issues.length>1?h`<details><summary>查看其余 ${c.issues.length-1} 项原因</summary><p>${c.issues.slice(1).map(rateIssue).join("、")}</p></details>`:null}`}
        <details><summary>核对供应商原件 · ${c.filename}</summary>
          <b>${c.subject}</b><p>${c.sender} · ${stamp(c.received_at,true)}</p>
          <pre class="wrap">${c.terms}</pre><small>SHA-256　${c.sha}</small>
        </details>
      </div>
      ${button((c.required?"关联 ":"留档 ")+c.code,"candidate",c.required?"primary":"",c.filename,"file")}
    </div>`)}
  </div>`;
}

export function proofPreview(s,filename){
  const c=s.supplements?.find(item=>item.filename===filename);
  if(!c)return;
  return h`<div class="proof-choice"><b>${c.code} · ${c.matches?"货量相符，关联后仍须核价":"只作对照，不能用来确认本票直飞"}</b>
    <p>本票 ${s.q.boxes} 箱 · ${Number(s.q.gross_kg)} kg · ${Number(s.q.volume_cbm)} m³</p>
    <p>补证 ${c.boxes} 箱 · ${Number(c.kg)} kg · ${Number(c.cbm)} m³</p>
    <small>关联不会新增费用或预留舱位。</small></div>`;
}

export function candidate(s,filename){
  const proof=s.supplements.find(m=>m.filename===filename);
  const c=proof||s.candidates.find(m=>m.filename===filename);
  if(!c)throw Error("候选已变化，请重新核对。");
  modal("核对关联范围",h`<form data-evidence="mail.link">
    <h3>${s.q.reference} · ${c.supplier} · ${c.code}</h3>
    <p>本票 ${s.q.boxes} 箱 · 毛重 ${Number(s.q.gross_kg)} kg · ${Number(s.q.volume_cbm)} m³ · ${stamp(s.q.ready_at,true)} 备齐</p>
    <div class="billing-note">
      ${proof?supplementScope(c):c.required?h`<b>运价原信 · ${c.transfer} · 预计 ${c.days} 天</b>
        <p>每计费公斤 USD ${c.per_kg}，安检费每票 USD ${c.security}。需在上海时间 ${stamp(c.valid_before,true)} 前接受运价。</p>
        <small>时效是预计天数，不能据此认定直飞或已留舱。</small>`:h`<p>未列入 · ${c.issues.map(rateIssue).join("、")}</p>`}
    </div>
    <p>${c.subject} · ${c.sender}</p><b>关联前请核对供应商邮件正文</b><pre class="wrap">${c.terms}</pre>
    <p class="hint">${proof?supplementText(c)+" 关联补证会重核适用范围，原核价可能失效。不新增费用。":
      c.required?"只将这封原信关联到本票，尚未核价。":"这份材料未列入核价。关联仅供对照，仍须按当前条件复查。"}</p>
    <input type="hidden" name="filename" value="${filename}">
    ${reasonInput("关联原因",proof?"核对补证与本票货量和运输要求的适用范围":c.required?"核实已有报价的来源及本票范围":"留存不适用依据供核对")}
    <footer><button class="primary">预览变化</button></footer></form>`);
}

function progress(s,row){
  const c=s.coverage;
  if(!c)return null;
  const mine=row.owner_id===s.me.id;
  const waiting=s.rates.filter(r=>c.permitted.includes(r.link)&&(!r.checked||c.recheck.includes(r.link)));
  const excluded=s.rates.filter(r=>!r.eligible&&!r.transfer_pending);
  const note=c.complete?"费用已核齐，仍须交回给"+s.q.owner+"。":!c.total?"尚无可交回的有效方案。请补充原件或说明原因退回。":
    c.missing.length?"待关联 "+c.missing.join("、"):c.pending.length?"待补证 "+c.pending.join("、"):
    waiting.length?"待核 "+waiting.map(r=>r.code).join("、"):"范围或依据有变化，请核实或退回。";
  return h`<div class="rate-coverage">
    <b>${c.total?"费用已核 "+c.done+"/"+c.total:"范围待核"} · ${row.owner} 负责交回</b>
    <span>${mine?note:c.complete?"核齐待交回":"尚未交回"}</span>
    ${c.checks.some(v=>v.reconfirm)?h`<span>其中 ${c.checks.filter(v=>v.reconfirm).length} 份沿用上次核价，交回时仍须复核。</span>`:null}
    ${mine?proofNote(s):null}
    ${s.rates.filter(r=>r.eligible&&r.transfer_sources?.length).map(r=>h`<small>
       ${r.code} · ${r.transfer_sources.map(p=>p.verdict).join("、")}。${r.transfer==="全程直飞有据"?"航班和舱位未确认。":"仍可按原价核算，不能承诺直飞。"}</small>`)}
    ${mine&&c.complete&&s.supplements.some(p=>p.matches)?h`<p>若先交回，本次只使用已核实的依据，不能据此承诺直飞。</p>`:null}
    ${mine&&(c.missing.length||c.pending.length)?h`<span class="alt-source">也可另选已有原件 ${button("关联待核原件","evidence-form","text","mail.link","file")}</span>`:null}
    ${mine?waiting.map(r=>button("核对 "+r.code,"inspect-rate","",r.link,"chevron")):null}
    ${c.checks.map(v=>h`<small>${v.code} · USD ${v.cost} / 票 · ${v.reconfirm?"交回时需复核本人原回执":"本轮已核"}</small>`)}
    ${excluded.map(r=>h`<details><summary>${r.code} 未列入 · ${rateIssue(r.issues[0])}</summary>${r.issues.slice(1).map(rateIssue).join("、")}</details>`)}
  </div>`;
}

export function returnInfo(p){
  if(!p)return "";
  const parts=[p.checked.length?"已核 "+p.checked.join("、"):"未核完任何一份"];
  if(p.remaining.length)parts.push("待核 "+p.remaining.join("、"));
  if(p.unresolved)parts.push("另有 "+p.unresolved+" 份范围待核");
  return "退回时"+parts.join("，")+"。本次未正式交回。";
}

export const staleHelp=(s,r)=>r.basis!==s.q.basis||s.q.holds.length>0||
  r.checks.some(c=>!s.rates.some(x=>x.link===c.link&&x.checked&&x.binding===c.binding));

function assignment(s,r,actions){
  const q=s.q;
  if(staleHelp(s,r))return null;
  const offered=r.state==="offered";
  const mine=actions.length>0;
  const ready=s.coverage?.complete;
  const late=Date.parse(r.due_at)<=Date.parse(s.me.at);
  const prior=s.help.find(h=>h.state==="done")?.scope.gross_kg;
  const customer=customerTiming(q,s.me,r.due_at);
  const question=offered?(mine?"接手这次核价吗？":"等待"+r.pending+"接手核价"):
    !mine?"等待"+r.owner+"核对运价":ready?s.supplements.some(p=>p.matches)?"费用已核，还要核对直飞证明吗？":"成本都核实了吗，可以交回吗？":"哪些运价能用于这票货？";
  const pricing=!!r.scope.proposal;
  const write=pricing&&ready&&mine&&!offered&&!s.commissioned.length&&s.me.actions.includes("draft.save");
  const costs=write?s.rates.filter(x=>x.checked&&x.eligible&&s.coverage.permitted.includes(x.link)):[];
  const note=pricing?(mine?(offered?"接手后须核齐成本，并交一份有效的内部售价稿。":"核齐成本后在下方选定一家，起草受托售价。交回后由"+q.owner+"安排选用。"):"本次须交回核价和一份内部售价，客户仍由"+q.owner+"负责。"):!mine?"接手、核实、交回分别记录。交回后销售才能按本轮结果定价。":
    offered?"接手后逐份核对已有运价、费用和时效，再交回给"+q.owner+"。不联系供应商，也不接管客户。":
    ready?"请核对每份成本和排除原因。交回后由"+q.owner+"决定售价。":
    s.coverage?.missing.length?"用下方“关联”把已有报价原件放入本票，再核对每份成本。":
    s.coverage?.pending.length?"先核实直飞依据，还不能证明时请退回说明缺口。":
    "逐份核对适用条件和成本。缺少依据时，说明原因退回。";
  return h`<div class="rate-decision">
    <h2>${question}</h2><p>${q.reference} · ${q.cargo} · ${q.boxes} 箱 · ${Number(q.gross_kg)} kg · ${Number(q.volume_cbm)} m³ · ${q.preference}</p>
    ${prior&&Number(prior)!==Number(q.gross_kg)?h`<p class="change-reason">上次交回按毛重 ${Number(prior)} kg。现为 ${Number(q.gross_kg)} kg，${ready?"本轮费用已经重核，尚未交回。":"按当前重量核对费用和直飞依据。"}</p>`:null}
    <p>${note}</p>
    ${costs.map(x=>button("去 "+x.code+" 成本明细起草售价","inspect-rate","",x.link,"chevron"))}
    ${mine&&!offered?s.candidates.some(c=>c.required)?button("定位待关联回价","rate-jump","text","link","chevron"):
      ready&&actions.includes("return")?button("定位交回按钮","rate-jump","text","return","chevron"):null:null}
    <p class="rate-deadlines"><b class="${late?"late":""}">${late?"核价已到期 · ":"核价交回 "}${stamp(r.due_at,true)}</b>
      <span class="${customer.late||customer.conflict?"late":""}">${q.owner}${q.owner_id===s.me.id?"":"负责对客"} · ${customer.kind}${customer.late?"已超时，原定 ":"截止 "}${customer.at}${customer.conflict&&q.owner_id===s.me.id?"，不要等核价交回":""}</span>
      ${q.owner_id===s.me.id&&(customer.late||customer.conflict)?button("核对客户回复记录","tab","text","sources"):null}</p>
  </div>`;
}

export function handoff(s){
  const row=s.help.find(open);
  const canAsk=s.can_request;
  const draftDue=row?.scope.proposal&&!s.commissioned.length;
  const incomplete=s.coverage?.total&&!s.coverage.complete||draftDue;
  const stale=r=>staleHelp(s,r);
  const actions=row&&s.me.actions.includes("buy.respond")?
    row.state==="offered"&&row.pending_id===s.me.id?stale(row)?["decline"]:["accept","decline"]:
    row.state==="accepted"&&row.owner_id===s.me.id?stale(row)||incomplete?["release"]:["return","release"]:[]:[];
  const selected=s.rates.find(x=>x.choice_version);
  const own=s.method?.self_buy&&!row&&!s.requires_review&&!s.cover;
  if(!own&&!canAsk&&!s.help.length&&!selected)return null;
  const lines=s.help.map(r=>h`<div class="help-row">
      ${r===row?assignment(s,r,actions):null}
      <span>${r.state==="offered"?r.pending+" 待接手 · 接手前由"+r.owner+"跟进":r.owner+" "+states[r.state]+(r.state==="accepted"?"核价":"")}${!open(r)||stale(r)?" · 交回期限 "+stamp(r.due_at,true):""}</span>
      ${stale(r)?h`<strong>${open(r)?"核价依据已变，请退回后由对客主责重新安排。":"历史协助 · 原结果不能沿用，请按当前依据核实。"}</strong>`:null}
      ${r===row?h`<small>${r.requester} 最初提请 · ${r.note||r.scope.requirement} · 本次交给${s.q.owner}</small>`:null}
      ${r===row&&(r.scope.fixed&&Object.keys(r.scope.fixed).length||r.scope.proposal)?h`<b>${r.scope.requirement}</b>`:null}
      ${r===row&&!stale(r)?progress(s,r):null}
      ${r===row&&r.scope.proposal&&s.coverage?.complete&&r.owner_id===s.me.id?h`<p>${s.commissioned.length?"成本和售价已准备，请核对要交回的具体稿。":"仅核完费用还未交齐。请在成本明细下起草受托售价。"}</p>`:null}
      ${r.state==="returned"?h`<small>${r.reason} · ${returnInfo(r.scope.progress)||(r.scope.checked_count!=null?"退回时已核 "+r.scope.checked_count+" 份，未正式交回。":"未正式交回。")}退回后由对客主责跟进。</small>`:null}
      ${r===row?actions.map(k=>button(steps[k],"help",["accept","return"].includes(k)&&s.coverage?.total!==0?"primary":"",k)):null}
      ${r===row&&s.q.owner_id===s.me.id&&s.me.actions.includes("buy.recall")?button("收回核价委托","office","text","withdraw"):null}
      ${button("协助履历","chain","text","help/"+r.id)}
      ${r.checks.map(c=>h`<small>${c.code} · USD ${c.cost} / 票 · ${stale(r)?"历史核价":"交回时核价"}</small>`)}
    </div>`);
  return h`<section class="panel handoff"><div class="between"><b>对客跟进 · ${s.q.owner}</b>
    ${canAsk?button(s.method?.full_price?"委托核价与定价":"请同事核价","help","","request","people"):null}
    ${selected?button("选用与依据","chain","text","selection","stack"):null}</div>
    ${own?h`<div class="case-step"><div><h2>${s.rates.some(r=>r.selected)?"已内部选用，仍由你跟进客户":"本票可由你自己核价、定价和选用"}</h2>
      <p>先关联本批需要的已有回价，核对报价明细并核价，再起草内部稿。只选稿件，不发给客户。</p></div></div>${candidates(s)}`:null}
    ${lines[0]}
    ${row&&s.coverage&&row.owner_id===s.me.id&&!stale(row)?candidates(s):null}
    ${!row&&s.help[0]?.state==="done"&&s.review_state&&!canAsk&&(!stale(s.help[0])||s.review_log)?h`<div class="case-step">
      <div><h2>${stale(s.help[0])?"上次核价仅供回查":s.help[0].owner+" 已交回核价"}</h2>
        <p>${s.review_log?"请查看本票的送选进度、办理回执与下一位负责人。":s.help[0].scope.delivered?"已交整份内部售价，请对照指定稿及成本后安排选用。":s.q.owner_id===s.me.id?"请核对每份成本，保存内部稿后再决定是否送选。":"对客和定价由 "+s.q.owner+" 负责。新的委托会在我的工作中更新。"}</p></div>
      <a class="review-link" href="/decisions/${s.q.id}">${s.q.owner_id===s.me.id&&!s.review_log?(s.help[0].scope.delivered?"核对交回的售价":"查看核价并定价"):"查看本票工作"}</a>
    </div>`:null}
    ${lines.length>1?h`<details class="past-rates"><summary>此前的核价协助 · ${lines.length-1} 次</summary>${lines.slice(1)}</details>`:null}
  </section>`;
}

// Match the receipt, not the displayed offer code. Never project current terms onto an old check.
export function returnFacts(checks,rates,gross){
  if(!checks?.length)return null;
  return h`<section class="return-facts" aria-label="本轮核价事实">
    <b>核价回执 · 每票成本${gross?" · 毛重 "+Number(gross)+" kg":""}</b>
    ${checks.map(c=>{
      const r=rates.find(v=>v.link===c.link&&v.check_version===c.version&&v.cost===c.cost&&
        (v.binding!==undefined?v.checked&&v.binding===c.binding:v.verified&&v.receipt===c.receipt));
      return h`<div>
        <b>${c.code} · USD ${c.cost}</b>
        ${r?h`<p>计费重 ${Number(r.chargeable)} kg · 含安检费 USD ${r.security}</p>
          <p>${r.transfer} · 预计 ${r.days} 天</p>
          <small>${stamp(r.valid_before,true)} 前接受运价（上海）</small>`:
          h`<p>仅回查原金额。当前条件不同或依据不可用，不能沿用。</p>`}
        <small>${c.reconfirm?"复核本人原回执 ":"核价回执 "}${c.receipt.slice(0,8)}</small>
      </div>`;
    })}
    <small>班期、舱位未确认。修改说明不会改变核价。</small>
  </section>`;
}

// The buyer can share an exclusion without giving access to an unlinked supplier original.
function handbackReason(s,excluded){
  const pending=s.supplements.filter(p=>p.matches);
  const note=pending.length?"本轮未采用待核补证，不能承诺直飞。":"本轮按已有依据核价。";
  const omissions=excluded.map(r=>{
    const issue=r.issues[0]||"适用范围待核";
    const why=[...new Set(r.security===null?[issue,"缺安检费"]:[issue])].map(rateIssue).join("、");
    return r.code+" 未列入，"+why+"。";
  }).join("");
  return note.length+omissions.length<=100?note+omissions:note+"另有 "+excluded.length+" 份回价未列入，请核对排除理由。";
}

function handbackInfo(s,excluded){
  const checks=s.coverage?.checks||[];
  return h`${returnFacts(checks,s.rates,s.q.gross_kg)}
    ${checks.map(c=>{
      const r=s.rates.find(row=>row.link===c.link&&row.binding===c.binding&&row.check_version===c.version);
      if(!r)return null;
      const proofs=(r.transfer_sources||[]).map(ref=>ref.verdict);
      if(s.supplements.some(p=>p.parent_link===r.link&&!p.matches))proofs.push("补证件数、毛重或体积与本票不符，原费用另核");
      return proofs.length?h`<p class="proof-choice">${r.code} · ${proofs.join("。")}</p>`:null;
    })}
    ${excluded.length?h`<details><summary>核对 ${excluded.length} 份未列入的回价</summary>
      ${excluded.map(r=>h`<p>${r.code} · ${r.issues.map(rateIssue).join("、")||"适用范围待核"}</p>`)}
      <small>已关联的原件和系统排除理由可由有权限的销售查看。未关联的原邮件不会随说明转交，请写明需分享的排除理由。</small>
    </details>`:null}`;
}

export function form(s,step,run){
  const suggestion=run?.result;
  const request=step==="request", row=s.help.find(open);
  const choices=(s.method?.people||s.me.members.filter(m=>m.id!==s.me.id&&["buy","lead"].includes(m.role)))
    .map(m=>[m.id,m.name+" · "+roles[m.role]]);
  const excluded=[...s.candidates.filter(c=>!c.required),...s.rates.filter(r=>!r.eligible&&!r.transfer_pending)];
  const full=request?s.method?.full_price:row?.scope.proposal;
  const reason=suggestion?.kind==="evidence"||suggestion?.kind==="request"?suggestion.text:request&&full?"请按本批依据核齐费用并交一份内部售价稿。":request?"核对本票可用运价、时效和附加费，按当前依据交回。":
    step==="accept"?"接手核对本票已有运价，按约定时间交回。":
    step==="return"?handbackReason(s,excluded):"";
  const deadline=s.q.promise_due||s.q.due_at;
  const due=suggestedTime(s.me.at,30,deadline);
  modal(request?(full?"委托核价与定价":"请同事核价"):steps[step],h`<form data-prepared-by="${run?.id||""}" data-help="${step}" data-uid="${s.q.id}" data-owner="${s.q.owner_id}" data-version="${s.q.version}">
    <p class="hint">${s.q.reference} · 毛重 ${Number(s.q.gross_kg)} kg · 体积 ${Number(s.q.volume_cbm)} m³ · ${s.q.preference}<br>对客主责仍为 ${s.q.owner}。只核对已有运价，不联系供应商。</p>
    ${full?h`<p class="proof-choice">除核实本批成本，还须交一份内部售价稿。需另行决定是否选用。</p>`:null}
    ${full&&step==="return"?pick("交回哪份内部售价", "draft",s.drafts.filter(d=>s.commissioned.includes(d.id)).map(d=>[d.id,d.code+" · 第 "+d.sequence+" 版 · USD "+d.sale+" · 预计毛利 "+d.profit])):null}
    ${step==="return"&&s.supplements.some(p=>p.matches)?h`<div class="proof-choice">
      <b>${s.supplements.filter(p=>p.matches).map(p=>p.code).join("、")} · 继续交回将不采用未关联的直飞证明</b>
      <p>可以关闭窗口，先查看并核对证明。若按现有材料交回，请在下方说明原因。交回后销售不能据此承诺直飞。</p>
    </div>`:null}
    ${request?h`${pick("请谁核价","to",choices,suggestion?.to||s.method?.suggested)}
      ${!suggestion?.to&&s.method?.suggested?h`<small>按你的已确认分工建议预选。可手动改人，只影响本票。</small>`:null}
      ${s.rates.some(r=>r.eligible||r.transfer_pending)?h`<fieldset class="target-rates"><legend>本次核价范围</legend>
        <small>不勾选时核对本票全部适用回价。只核指定几份时请勾选。</small>
        ${s.rates.filter(r=>r.eligible||r.transfer_pending).map(r=>h`<label class="scope-check">
          <input type="checkbox" name="target" value="${r.link}" ${suggestion?.targets?.includes(r.link)?"checked":""}> ${r.code} · ${r.supplier}</label>`)}
        </fieldset>`:null}
      ${field("交回时间（上海时间）","due_at",due,"datetime-local")}<small>可调整。客户期限 ${stamp(deadline,true)} 不变，接手前仍由你负责。</small>`:
      h`<p>${row.requester} 最初提请 · ${stamp(row.due_at,true)} 之前交回给${s.q.owner}</p>`}
    ${!reason?h`<small>请告诉 ${s.q.owner} 还缺什么，方便重新安排核价。</small>`:null}
    ${step==="return"?h`${handbackInfo(s,excluded)}
      <p>给${s.q.owner}的补充说明 · 请确认要分享的排除理由。未关联的原邮件不会随说明转交。</p>`:null}
    ${reasonInput("办理原因",reason,step==="return"||!!suggestion)}<footer><button class="primary">预览变化</button></footer>
    </form>`);
}
export function params(s,f){
  const decision=f.dataset.help;
  const {reason,to,due_at}=Object.fromEntries(new FormData(f));
  const targets=new FormData(f).getAll("target");
  if(decision==="request")return ["buy.request",{id:s.q.id,version:s.q.version,reason,to:Number(to),due_at:due_at+":00+08:00",...(targets.length?{targets}:{})}];
  const {id,version}=s.help.find(open);
  const draft=f.elements.draft&&s.drafts.find(d=>d.id===f.elements.draft.value);
  return ["buy.respond",{id,version,reason,decision,...(draft?{draft:draft.id,draft_version:draft.version}:{}),recipient:Number(f.dataset.owner),contact_version:Number(f.dataset.version)}];
}
export function preview(p,s){
  const r=p.impact, scope=r.scope||r.before.scope;
  const customer=customerTiming(s.q,s.me,r.due_at||r.before?.due_at);
  const effect=r.delivered?"本次成本和指定内部售价稿一起交回给"+r.contact_owner+"，还没有选用。":r.to?"等"+r.to+"接手。接手前仍由"+r.contact_owner+"跟进。":r.checks.length?"按下列结果交回，由"+r.contact_owner+"决定售价。":r.expected?.length?"接手后仍需逐份核价并交回。":"请核对本次办理范围。";
  return h`<p class="preview-purpose">${effect}本次不回复客户，不联系供应商。</p>
    ${r.to&&!customer.late&&!customer.conflict?h`<p>${replyMargin(s.q.promise_due||s.q.due_at,r.due_at,customer.kind)}</p>`:null}
    ${r.to&&(customer.late||customer.conflict)?h`<p class="hint caution clock-risk"><b>${r.contact_owner}，不要等核价交回。</b>
      ${customer.kind}${customer.late?"已超时，原定 ":"截止 "}${customer.at}（上海）。请先核对联系记录，或返回修改交回时间。演练中不要联系真实客户。</p>`:null}
    ${r.delivered?h`<div class="proof-choice">${s.rates.find(x=>x.link===r.delivered.link)?.code} · 第 ${r.delivered.sequence} 版 · 售价 USD ${r.delivered.sale} · 成本 USD ${r.delivered.cost}</div>`:null}
    ${r.checks?.length?h`${returnFacts(r.checks,s.rates,s.q.gross_kg)}
      <p>核价人的补充说明会随回执交给${r.contact_owner}。请核对费用、运输限制和排除理由。</p>`:null}
    ${r.deferred_proofs?.length?h`<p class="proof-choice"><b>${r.deferred_proofs.map(([code])=>code).join("、")} · 本次不采用未关联的补证</b>。不能承诺直飞。若要核对，请关闭窗口回到本票。</p>`:null}
    ${facts([["本票",scope.reference],["对客主责",r.contact_owner],["核价",r.to||r.effect],
    ["范围",scope.requirement],["核价交回时间",stamp(r.due_at||r.before.due_at,true)],
    ...(r.missing?.length?[["待关联",r.missing.join("、")]]:[]),
    ...(r.progress?[["退回范围",returnInfo(r.progress)]]:[]),
    ...(r.held||[]).map(k=>[k.code,"保留核价 "+k.receipt.slice(0,8)+"，不计作交齐"])])}`;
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
        <p>计费重 ${x.chargeable} kg · USD ${x.cost} · 询价 v${x.version} · ${x.binding===r?.binding?"当前依据":"历史依据"}</p>
        ${d?button("核对内部稿 v"+d.sequence,"see-draft","text",d.id):null}
        ${r?button("运价原件","proof","text",r.link):null}
        ${x.requirement?button("客户要求","proof","text",x.requirement):null}
        ${kind==="selection"?button("核价履历","chain","text","rate_check/"+x.link):null}`}
    </section>`;
  })}`);
}
