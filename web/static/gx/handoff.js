// SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
// All business effects are signed by the existing action preview. This module presents the choice.
import {insertOption} from "./prepare.js";
import {replyMargin} from "./coordination.js";
import {h,field,icon,modal,stamp,shanghai} from "./ui.js";

export const action=(label,key,cls="",id="",symbol="")=>h`<button type="button" class="${cls}" data-choice="${key}" data-value="${id}">${symbol?icon(symbol,16):null}${label}</button>`;
export const usd=x=>x==null?"—":Number(x).toLocaleString("en-US",{minimumFractionDigits:2,maximumFractionDigits:2});
export const day=value=>stamp(value,true);
export const stateText={price:"待定价",hold:"待复核",priced:"内部稿已存",returned:"核价已交回",
  offered:"送选待接",accepted:"选稿中",stale:"送选待处理",sentback:"已退回销售",selected:"内部选用完成",historical:"历史选用"};

export function reviewLink(s){
  if(!s.review_state)return null;
  const next=s.drafts?.some(d=>d.current)?"核对售价与内部选用":"核对内部售价";
  const label={rates:s.q.owner_id===s.me.id?next:"查看核价交回进度",
    returned:"查看送选退回原因",done:"查看选用记录"}[s.review_state]||"回到指定稿办理";
  return h`<a class="review-link" href="/decisions/${s.q.id}">${label}</a>`;
}
const edition=(o,d)=>o.label+"第 "+d.sequence+" 版";
// Never relabel a handoff from today's list. Older handoffs recorded the code only.
const match=(d,r)=>({label:r.scope.code,supplier:"送选时记录",...r.scope});
export function routeDuty(q,o){
  if(o.transfer==="需要中转"){
    return q.transfer_policy==="prefer_direct"?
      "该方案需要中转。内部选用不代表客户同意。"+q.owner+" 需核对客户原话，未明确同意中转时，采用前须征得客户同意。":
      "该方案需要中转，不能承诺直飞。请先核对客户限制。";
  }
  if(o.transfer==="缺直飞证明")return "本轮依据未证实直飞，不能承诺直飞。"+q.owner+" 仍需确认路线。";
  if(o.transfer==="中转条件待核")return "中转条件待核，不能承诺直飞。";
  return o.transfer==="全程直飞有据"?"本票有直飞依据，仍要确认具体航班。":o.transfer;
}
const back=()=>action("返回修改","revise");
const confirm=label=>action(label,"commit","primary","","check");
const cancel=()=>action("取消","cancel");
const reasonField=(label,value="")=>h`<label>${label}<textarea name="reason" aria-label="${label}" maxlength="240" required rows="4">${value}</textarea></label>`;

// Use the exact scope of this preview or handback. Never silently pick the first draft.
export const ticketLine=(d,x)=>h`<p class="decision-scope"><b>${d.customer} · ${x.reference||d.reference}</b>　毛重 ${Number(x.gross_kg??d.gross_kg)} kg${x.chargeable?" · 计费 "+x.chargeable+" kg":""}</p>`;

export function draftSummary(o,d,send=false,proof=true,unsent=false){
  return h`<section class="price-editor summary-draft">
    <div class="between"><span class="option-title"><strong>${o.label}</strong> ${d.code} · 第 ${d.sequence} 版</span>
    ${proof?action("核价依据",d.check_receipt?"original":"basis","text",d.link||o.link,"file"):null}</div>
    ${unsent?h`<div class="decision-kicker">${icon("check",16)} <span>已保存，尚未送选</span></div>`:null}
    <p>${o.supplier} · 预计 ${d.days??o.days} 天 · ${d.transfer??o.transfer}</p>
    <div data-estimate><div><span>每票售价 · USD</span><strong>${usd(d.sale)}</strong></div>
    <div><span>采购成本</span><b>${usd(d.cost)}</b></div><div><span>预计毛利</span><b>${usd(d.profit)}</b></div></div>
    ${d.policy?.required?h`<p class="loss-note">按本稿送选条件，预计毛利 USD ${usd(d.profit)}，比企业门槛 USD ${usd(d.policy.threshold)} 少 USD ${usd(d.policy.shortfall)}。仅指定主管可决定是否内部选用。</p>`:null}
    ${Number(d.profit)<=0?h`<p class="loss-note">${Number(d.profit)<0?"售价低于采购成本，预计亏损。":"售价与采购成本相同，预计毛利为零。"}请核实定价依据。</p>`:null}
    <div class="decision-row"><small>内部稿 ${day(d.valid_before)} 前有效 · 上海　/　舱位未确认</small>
    ${send?action("送选"+edition(o,d),"send","primary",d.link,"chevron"):null}</div></section>`;
}

export function saved(s,again=false){
  const d=s.item,current=d.options.filter(o=>o.current);
  if(!current.length&&d.delivery.commissioned)return h`<div class="decision-lead">
    <h1>本次交回的售价稿已不可用</h1><p>旧稿只供核对。由${d.owner}跟进客户，请重新委托核价与定价。</p>
    ${d.options.some(o=>o.verified)&&!s.q.holds.length&&!s.q.missing.length?h`<a class="decision-link" href="/inquiries/${d.inquiry}#compare">重新安排核价</a>`:null}</div>`;
  if(!current.length)return d.options.some(o=>o.verified)?h`<p>已有新的核价依据，需要重新定价。</p>${action("继续调整","compare","primary")}`:null;
  const unpriced=d.options.filter(o=>o.verified&&!o.current);
  const hasSlot=current.some(o=>o.current.latest_due);
  const allowed=d.accepting&&current.some(o=>o.current.reviewers.length>0)&&!s.q.pending_id;
  const conflict=d.due_at&&current.some(o=>Date.parse(d.due_at)<=Date.parse(o.current.valid_before));
  const seen=new Set(d.review?[d.review.scope.draft,...d.review.previous.map(v=>v.draft)]:[]);
  return h`${again?h`<h3 class="again">重新安排</h3>`:h`<div class="decision-lead">
      <div class="decision-kicker">${icon("check",16)} <span>已保存，尚未送选</span></div>
      <h1>核对内部稿</h1><p>${!hasSlot||!allowed?"已保留内部稿，暂时不能发起送选。":
        d.delivery.commissioned?"核对同事交回的内部售价。你可以保留或送选这份稿，不能直接改价。送选不会发给客户。":
        current.length>1?"已存 "+current.length+" 份。请向下比较时效、限制和预计毛利，只送其中一份给同事判断。其余保留。":"想交给同事判断这份稿能否选用吗？可先保留或继续调整，送选也不会发给客户。"}</p></div>`}
    ${!hasSlot?h`<div class="handoff-warning"><b>没有可选的交回时间</b>
      <p>${d.owner} 仍负责客户跟进。${conflict?h`交回须早于 ${day(d.due_at)} 的${d.replied_at?"承诺反馈":"首次回复"}期限。
        请立即跟进，只有已有真实回复才可登记。<a href="/inquiries/${d.inquiry}#sources">核对客户回复依据</a>`:
        d.delivery.commissioned?"内部稿即将失效，请重新委托核价与定价。":"内部稿即将失效，请核实采购有效期后调整稿件。"}</p></div>`:null}
    ${s.q.pending_id?h`<p class="handoff-warning">询价正在交接，请先核实对客主责。</p>`:!d.accepting?h`<p class="handoff-warning">维护期间暂停新送选。内部稿已保留，请继续跟进客户。</p>`:!allowed?h`<p class="handoff-warning">没有在岗且具备选用资格的同事，请先联系主管。客户仍由你跟进。</p>`:null}
    <div class="saved-drafts">${current.map(o=>h`${o.current.policy?.threshold&&!o.current.policy.required?h`<p class="handoff-instruction">预计毛利达到企业门槛 USD ${o.current.policy.threshold}，可请有资格的同事选用。</p>`:null}
      ${draftSummary(o,o.current,allowed&&o.current.latest_due&&o.current.reviewers.length>0,true,again&&!seen.has(o.current.id))}
      ${hasSlot&&!o.current.latest_due?h`<p class="handoff-warning">${o.code} 没有可选的交回时间，请复核有效期。</p>`:null}`)}</div>
    ${d.delivery.commissioned?h`<p>仅能送选本次交回的指定售价稿。对客主责仍是 ${d.owner}。</p>`:unpriced.length?h`<section class="handoff-instruction"><b>还有 ${unpriced.length} 份已核回价没有本轮定价</b>
      <p>可继续存一份备选。已保存的内部稿都会保留，送选须另外确认。</p>
      ${unpriced.map(o=>action((o.previous?"调整 ":"填写 ")+o.code+" 售价","edit","choose-price",o.link,"chevron"))}</section>`:null}
    ${d.delivery.commissioned?null:action("继续调整","compare","", "","back")}`;
}

// Only compare current, checked purchases. Another price is never submitted with this one.
function comparison(d,x){
  if(!d.options.some(o=>o.verified&&o.link===x.link))return null;
  return d.options.filter(o=>o.verified&&o.eligible&&o.link!==x.link).map(o=>{
    const cents=Math.round(Number(o.cost)*100)-Math.round(Number(x.cost)*100);
    const days=Number(o.days)-Number(x.days);
    if(!Number.isFinite(cents)||!Number.isFinite(days))return null;
    const cost=cents===0?"相同":(cents>0?"多 ":"少 ")+usd(Math.abs(cents)/100)+" USD";
    const time=days===0?"时效相同":(days>0?"慢 ":"快 ")+Math.abs(days)+" 天";
    return h`<p class="route-cost">仅供对照 · ${o.code} · ${o.transfer}。比 ${x.code} 采购成本${cost}，预计${time}。</p>`;
  });
}

function alternatives(d,r){
  const others=d.options.filter(o=>o.verified&&o.link!==r.scope.link);
  if(!others.length)return null;
  return h`<details class="omitted" data-compare-rates><summary>看其他核价 · 仅供对照</summary>
    ${others.map(o=>h`<div><b>${o.label} · ${o.code}</b>　预计 ${o.days} 天 · ${o.transfer} · 成本 USD ${o.cost}
      ${action("查看依据","basis","text",o.link)}</div>`)}
    <p>${d.seller?"如需改送其他方案，请先收回送选，再重新指定。":r.state==="offered"?"接手后只能判断指定稿。若需另选，请拒绝接手并给销售说明原因。":"如需另选，请退回补充，由销售重新指定。"}</p></details>`;
}

export const replyLink=d=>h`<a class="reply-link" href="/inquiries/${d.inquiry}#sources">查我方首次回复记录 ${icon("chevron",16)}</a>`;
export function handoff(s){
  const d=s.item,r=d.review,x=r.scope,o=match(d,r),name=edition(o,x),who=r.reviewer;
  const seller=d.seller,chose=d.state==="selected",outdated=d.state==="historical";
  const finished=chose||outdated,returned=d.state==="sentback",stale=d.state==="stale";
  const pending=r.state==="offered",scope=pending?"接手不会选用这份稿。请先决定能否按时核对，不能接手请说明原因。":"请核对指定版本、预计毛利和运输限制。只能选这份稿，或说明原因退回。";
  const title=finished?(chose?who+"已选用"+name:name+"的选用依据已变"):
    returned?r.actor+" · "+r.outcome:stale?"这次送选需要重新核对":
    seller?(pending?"等待"+who+"接手":who+"正在选稿"):
    pending?r.requester+"请你判断"+name:"是否选用"+name+"？";
  const customer=(d.replied_at?"我方已登记首次回复。":"未登记首次回复，由"+d.owner+"核对联系记录。若尚未回复客户，")+d.owner+
    (d.due_at?(d.overdue?"需立即跟进，原定 ":"仍需在 ")+day(d.due_at)+(d.overdue?"":" 前")+(d.replied_at?"反馈方案。":"首次回复。"):"继续跟进客户。");
  const note=finished?(chose?"本次练习已完成。只在公司内部生效，没有发信或订舱。"+
    (!seller?"你无需回复客户。":!d.replied_at?"首次回复保留未登记，无需补录。":""):"已保留当时结果，当前不能沿用。"):
    returned?"未选用。"+customer:stale?r.issue:
    seller?(pending?"你仍负责跟进送选，接手后由"+who+"判断。":"本次内部选稿由"+who+"负责。")+customer:
      scope+"对客由"+d.owner+"负责，你无需查联系记录或回复客户。"+
        (d.due_at?(d.replied_at?"承诺反馈":"首次回复")+(d.overdue?"已到期，原定 ":"截止 ")+day(d.due_at)+"。":"");
  const stampText=finished||returned?day(r.at)+" · "+stateText[d.state]:
    day(r.due_at)+" 前交回 · 上海"+(stale?" · 请勿沿用旧稿":"");
  return h`<div class="decision-lead handoff-lead">
    <div class="decision-kicker">${icon(finished||returned?"check":"time",16)} ${stampText}</div>
    <h1>${title}</h1><p>${note}</p>
    ${finished?h`<p>正式业务 · ${customer}</p>`:null}</div>
    ${chose&&seller?h`<section class="after-choice">
      <div><b>可选查看 · 不改变结果</b>
      <p>${routeDuty(d,x)}</p><p>正式审批、付款条件、航班和舱位仍需确认。演练中不要联系真实客户。</p>
      <small>发现错误请暂停使用，由${d.owner}核对客户原件和选用版本。</small></div>
      <div class="next-contact">${action("校对客户版草稿","proofread","primary","","file")}${replyLink(d)}</div></section>`:null}
    ${returned?h`<div class="handoff-instruction"><b>${x.code} 第 ${x.sequence} 版 · ${r.actor} 的说明</b><p>${r.reason}</p></div>`:null}
    ${returned&&seller?saved(s,true):h`
      ${draftSummary(o,x,false,!stale&&!outdated)}
      ${!finished&&!returned?h`<div class="handoff-instruction">
      <b>${r.requester} 的交办</b><p>${r.instruction}</p>
      ${!pending&&!stale&&x.draft_reason?h`<details class="rate-proof"><summary>拟价理由 · ${x.policy?.threshold?"企业毛利门槛 USD "+usd(x.policy.threshold):"本次送选未设置企业毛利门槛"}</summary>
        <p>${x.draft_reason}</p><small>这是拟价人的说明。内部选用不代表已批准对外报价。</small></details>`:null}
      <span>客户要求 · ${d.preference}　${routeDuty(d,x)}</span>
      ${!stale?comparison(d,x):null}</div>`:null}
      <div class="decision-row handoff-buttons">
      ${finished?action("查看选用回执","history",chose&&seller?"":"primary","","file"):returned?action("查看交接记录","history"):
        seller?action("收回送选","recall"):
        pending?h`${action("拒绝接手","decline")}${stale?null:action("接手选稿","accept","primary","","chevron")}`:
        h`${action("退回补充","return")}${stale?null:action("预览选用"+name,"pick","primary","","check")}`}
      </div>
      ${!finished&&!returned?alternatives(d,r):null}`}
      ${outdated&&seller?saved(s,true):null}
      ${!finished&&(!returned||seller)?action("查看交接记录","history","text","","file"):null}`;
}

const phase=(r,e)=>e.version===1?"指定送选":e.version===r.version&&r.outcome?r.outcome:"接手选稿";

export function reviewHistory(s){
  const r=s.review_log;
  if(!r)return null;
  return h`<section class="panel space" aria-label="内部送选履历">
    <div class="between"><h2>内部送选 · ${r.scope.code} 第 ${r.scope.sequence} 版</h2>${reviewLink(s)}</div>
    <p>${r.requester} 指定 ${r.reviewer} 选稿 · ${day(r.due_at)} 前交回 · 客户由 ${s.q.owner} 跟进</p>
    <ol class="timeline">${[...r.events].reverse().map(e=>h`<li>
      <div class="between"><strong>${e.actor} · ${phase(r,e)}</strong><small>${day(e.at)}</small></div>
      <p>${e.reason}</p><small>回执 ${e.receipt}</small></li>`)}
    ${r.previous.map(v=>h`<li><strong>此前 · ${v.code} 第 ${v.sequence} 版 · ${v.outcome}</strong>
      <p>${v.actor} · ${v.reason}</p><small>${day(v.at)} · 回执 ${v.receipt}</small></li>`)}</ol>
    </section>`;
}

export function trail(d){
  const r=d.review,x=r.scope;
  modal(r.state==="done"?"内部选用回执":"交接记录",h`<div class="decision-proof">
    ${ticketLine(d,x)}<h3>${d.reference} · ${x.code} 第 ${x.sequence} 版</h3>
    <p>每票售价 USD ${x.sale} · 成本 ${x.cost} · 预计毛利 ${x.profit}</p>
    <p>${routeDuty(d,x)}　${r.state==="done"?"原定 "+day(r.due_at)+" 前交回 · 实际交回 "+day(r.at):r.state==="returned"?"原定 "+day(r.due_at)+" 前交回":day(r.due_at)+" 前交回"}</p>
    ${r.state==="done"?h`<p>仅内部选用，未发信、未订舱。客户由 ${d.owner} 跟进。</p>`:null}
    ${[...r.events].reverse().map(e=>h`<section class="trail-step"><b>${e.actor} · ${phase(r,e)}</b>
      <p>${e.reason}</p><small>${day(e.at)} · 回执 ${e.receipt}</small></section>`)}
    <section class="trail-step"><b>改价依据</b><p>${x.draft_reason}</p>
      <small>存稿回执 ${x.draft_receipt}</small><small>核价回执 ${x.check_receipt}</small>
      ${action("当时的采购原件","original","text",x.link,"file")}</section>
    ${r.previous.map(v=>h`<section class="trail-step"><b>此前 · ${v.code} 第 ${v.sequence} 版 · ${v.outcome}</b><p>${v.actor}　${v.reason}</p><small>${day(v.at)} · 回执 ${v.receipt}</small></section>`)}</div>`);
}

const replyWords={decline:"拒接",return:"退回",recall:"收回"};

export function request(s,key,o,values={}){
  const d=s.item,forward=key==="send",draft=o?.current,people=draft?.reviewers||d.reviewers;
  const end=forward?Date.parse(draft.latest_due):0;
  if(forward&&!(end>Date.parse(s.at)))throw Error("没有可选的交回时间，请刷新后核对期限。");
  const due=values.due_at||shanghai(Math.min(Date.parse(s.at)+45*60000,end));
  const text=forward?"送选":replyWords[key];
  const prompt=forward?"只送这一稿，不发给客户。对客主责仍为"+d.owner+"。只有具备本次资格且有内部选用权限的同事能接手，查看本稿售价、成本和毛利，选用或退回。说明只需写判断重点，金额和仍有效的方案对照不用重抄。":"交还给 "+d.owner+" 跟进，保留原稿与客户回复期限。";
  const title=forward?"请同事选用"+edition(o,draft):text+"本次送选";
  modal(title,h`<form class="decision-form" id="handoff-form" data-step="${key}" data-link="${o?.link||""}">
    ${ticketLine(d,forward?draft:d.review.scope)}<p>${prompt}</p>
    ${forward&&draft.policy?.required?h`<p class="proof-choice">本稿预计毛利 USD ${draft.profit}，低于 USD ${draft.policy.threshold}。按企业要求，请指定主管核对。</p>`:null}
    ${forward?h`<div class="price-fields">
      <label>选用人<select required name="to" aria-label="选用人">
        ${people.length>1?h`<option value="">选择一位同事</option>`:null}
        ${people.map(m=>h`<option value="${m.id}" ${String(m.id)===values.to?"selected":""}>${m.name}</option>`)}</select></label>
      ${field("交回时间 · 上海","due_at",due,"datetime-local",h`min="${shanghai(Date.parse(s.at)+60000)}" max="${shanghai(end)}"`)}</div>
      <small>最晚可选 ${day(draft.latest_due)}。接手前仍由你负责。${d.due_at?(d.replied_at?'承诺反馈':'首次回复')+'截止 '+day(d.due_at)+'。':''}</small>
      <div data-insert-draft="${draft.id}" aria-live="polite">${insertOption(s,draft.code)}</div>${reasonField("给选用人的说明",values.reason??"请按本轮核价和客户要求核对 "+draft.code+"，仅在内部选用或说明原因退回。")}`:
      reasonField(text+"原因",values.reason)}
    <footer>${cancel()}<button type="submit" class="primary">预览${text} ${icon("chevron",16)}</button></footer></form>`);
}

export function submitRequest(s,form){
  const v=Object.fromEntries(new FormData(form)),key=form.dataset.step,d=s.item;
  const o=d.options.find(x=>x.link===form.dataset.link),x=o?.current;
  if(!v.reason.trim())throw Error("请填写具体说明。");
  s.revise=()=>{
    request(s,key,o,v);
    if(form.dataset.preparedBy)document.querySelector("#handoff-form").dataset.preparedBy=form.dataset.preparedBy;
  };
  if(key!=="send")return respond(s,key,v.reason.trim());
  const data={id:d.inquiry,version:d.version,link:x.link,draft:x.id,draft_version:x.version,
    to:Number(v.to),due_at:v.due_at+":00+08:00",reason:v.reason.trim()};
  return ["draft.submit",data,"核对送选范围",i=>h`${ticketLine(d,i.scope)}${draftSummary(o,i.scope,false,false)}
    <p><b>${i.reviewer} · ${day(i.due_at)} 前交回</b></p>
    <p>${replyMargin(d.due_at,i.due_at,d.replied_at?'承诺反馈':'首次回复')}</p>
    <p>客户原话 · ${d.preference}　${routeDuty(d,i.scope)}</p>${comparison(d,i.scope)}
    <p>你的说明 · ${data.reason}</p><p>只发送内部邀请。接手前由你跟进，对客主责仍为 ${i.contact_owner}。本次不转交客户。</p>
    <footer>${back()}${confirm("确认送选")}</footer>`];
}

export function respond(s,key,reason){
  const d=s.item,r=d.review,x=r.scope,accept=key==="accept",pick=key==="pick";
  const name=pick?"内部选用":accept?"接手":replyWords[key];
  const data=pick?{id:d.inquiry,version:d.version,link:x.link,draft:x.draft,draft_version:x.draft_version,
    review:r.job,review_version:r.version,reason:reason||"按本次送选范围内部选用 "+x.code+" 第 "+x.sequence+" 版，保留航线和舱位限制"}:
    {id:r.job,version:r.version,decision:key,reason:reason||"接手本次内部选稿，不承担对客回复"};
  return [pick?"buy.select":"draft.respond",data,"核对"+name+"范围",i=>{
    const ticket=pick?i.review:i.before;
    const note=pick?"仅在公司内部标记这份稿并交回结果。不会联系客户、发信或订舱。":
      accept?"接手后由你判断是否选用，尚未选择任何稿，不会联系客户。":"本次不选用，原稿不变。"+data.reason;
    return h`${ticketLine(d,ticket.scope)}${draftSummary(match(d,r),ticket.scope,false,false)}
      ${pick||accept?h`<p class="handoff-warning">客户要求 · ${d.preference}　${routeDuty(d,ticket.scope)}</p>`:null}
      <p>${note}</p><p>选稿交回 ${day(ticket.due_at)} · ${d.owner} 仍负责客户${d.due_at?"，"+day(d.due_at)+" 前"+(d.replied_at?"反馈方案":"首次回复"):""}。</p>
      ${pick?h`<label class="selection-reason">选用理由<textarea aria-label="选用理由" rows="4" required maxlength="240" name="pick_reason">${data.reason}</textarea></label>`:null}
      <footer>${accept||pick?cancel():back()}${confirm("确认"+name)}</footer>`;
  }];
}
