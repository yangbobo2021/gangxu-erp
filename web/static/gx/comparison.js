// SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
// Registered read-only components share the same selected evidence ID.
import {h,button,facts,icon,stamp,reasonInput} from "./ui.js";
import {transferLabel} from "./inquiry.js";
import {reviewLink,routeDuty} from "./handoff.js";
import {proofNote,rateIssue} from "./coordination.js";
const groups={"cost":"总成本","days":"时效"};
const amount=v=>v==null?"—":"$"+v;
export const standard={title:"供应商比选",columns:["code","cost","days","transfer","status"],scope:"all",sort:"cost",
    panels:["offers","costs","terms"]};
export const focused=s=>s.rates.find(r=>r.link===s.rate)||s.rates[0];

export function shown(s,view=standard){
  const selected=s.rates.filter(r=>(!view.only||r.code===view.only)&&
    (!view.members?.length||view.members.includes(r.code))&&
    (view.scope==="all"||(view.scope==="eligible"?r.eligible:!r.eligible)));
  return selected.sort((a,b)=>Number(b.eligible)-Number(a.eligible)||
      (a.eligible&&b.eligible?Number(a[view.sort])-Number(b[view.sort]):a.code.localeCompare(b.code)));
}
function status(r){
  if(r.selected)return "已选用";
  if(r.checked)return "已核价";
  if(r.eligible)return "可核价";
  if(r.transfer_pending)return r.transfer_pending;
  return r.applicable?"待核实":"不适用";
}
function cell(key,r){
  switch(key){
    case "code":return h`<span><b>${r.supplier}</b><small>${r.code}</small></span>`;
    case "cost":return h`<strong>${amount(r.cost)}</strong>`;
    case "days":return r.days==null?"—":r.days+" 天";
    case "status":return h`<span class="flag ${r.eligible?"":"amber"}">${status(r)}</span>`;
    case "issues":return r.issues.map(rateIssue).join("、")||"—";
    default:return typeof r[key]==="boolean"?(r[key]?"是":"否"):r[key]??"—";
  }
}
function offers(s,view,rows,r){
  const meta=s.catalog.topics.compare.fields;
  const label=k=>({code:"供应商",days:"时效",status:"进度"})[k]||meta[k].label;
  const count=rows.filter(x=>x.eligible).length;
  return h`<section class="panel compare" data-panel="offers" data-scope="${view.scope}">
    <div class="between"><h2>${view.title}</h2>${view.temporary?button("还原标准比选","standard","text"):h`<span class="rev">USD</span>`}</div>
    <div class="condition between"><strong>${transferLabel(s.q.transfer_policy)}</strong>
      ${s.q.transfer_policy?button("核对客户要求","source-go","text",s.q.checks.preference.link,"file"):null}</div>
    <p>${count} 份可核价（符合条件的总数） · 当前显示 ${rows.length} / ${s.rates.length} 份回价</p>
    <div class="filters">${Object.entries(groups).map(([key,name])=>button("按"+name,"sort",view.sort===key?"active":"",key))}</div>
    <div class="offer-grid" style="--count:${view.columns.length}">
    <div class="offer head">${view.columns.map(k=>h`<span data-key="${k}">${label(k)}</span>`)}</div>
    ${rows.map(rate=>h`<button type="button" class="offer" aria-pressed="${String(r?.link===rate.link)}"
      data-marked="${s.marked?.includes(rate.link)?"yes":"no"}" data-act="rate" data-id="${rate.link}" data-code="${rate.code}">
      ${view.columns.map((k,i)=>h`<span data-field="${k}"><small>${label(k)}</small>${i===0&&r?.link===rate.link?h`<small class="current-rate">正在查看</small>`:null}${cell(k,rate)}</span>`)}
    </button>`)}
    </div>
    <p>非同一范围、过期或缺少依据的回价不参加排名。</p>
  </section>`;
}
export function weightNote(v){
  if(!v)return null;
  return h`<section class="billing-note" aria-label="计费重量依据">
    <b>按${v.by_volume?"体积重":"毛重"}计费 · ${v.charged} kg</b>
    <p>毛重 ${Number(v.gross)} kg，体积 ${Number(v.volume)} m³ 折合约 ${v.volume_kg} kg。两者取大，向上取整到公斤。</p>
    <small>${Number(v.volume)} × 1,000,000 ÷ ${v.factor} ≈ ${v.volume_kg} kg · 适用 ${v.lower}–${v.upper} kg</small>
  </section>`;
}

function costs(s,r){
  const job=s.help.find(h=>["accepted","offered"].includes(h.state));
  const mine=!job||(job.state==="accepted"&&job.owner_id===s.me.id&&job.basis===s.q.basis&&s.coverage?.permitted.includes(r.link));
  const commissioned=mine&&job?.scope?.proposal&&s.coverage?.complete&&s.coverage.permitted.includes(r.link);
  const recheck=s.coverage?.recheck.includes(r.link);
  const mayCheck=r.eligible&&mine&&s.me.actions.includes("buy.check")&&(!r.checked||recheck);
  return h`<section data-panel="costs" data-code="${r.code}" class="panel space">
    <div class="between"><h2>${r.supplier} · ${r.code}</h2>${icon("stack")}</div>
    <small>正在查看 ${s.q.reference} · 毛重 ${Number(s.q.gross_kg)} kg · 货好 ${stamp(s.q.ready_at,true)} 上海</small>
    ${mine?proofNote(s,r):null}
    ${r.eligible?h`<div class="price"><small>采购总成本 · USD / 票</small><strong>${r.cost}</strong></div>`:h`<p class="hint caution">${r.issues.map(rateIssue).join("、")}</p>`}
    ${weightNote(s.billing?.[r.link])}
    ${facts([["服务",r.scope],["中转核对",r.transfer],["计费重",r.chargeable?r.chargeable+" kg":null],
     ["空运费",r.freight?amount(r.per_kg)+" × "+r.chargeable+" = "+amount(r.freight):null],["安检费",r.security?amount(r.security)+" / 票":"—"],
     ["供应商回价有效至",stamp(r.valid_before,true)+" 前（上海）"],["进度",status(r)],...(r.checked_by?[["核价经办人",r.checked_by]]:[])])}
    ${r.eligible?h`<p class="rate-risk">预计 ${r.days} 天 · ${routeDuty(s.q,r)}舱位和班期未确认。</p>`:null}
    ${job&&r.checked&&!commissioned&&!job.scope.proposal&&s.me.actions.includes("draft.save")?h`<p class="hint">${job.pending?"等待"+job.pending+"接手":job.owner+"正在核价"}，本轮交回后再定价。</p>`:null}
    <div class="actions">
    ${mayCheck?h`<p class="rate-boundary">只确认成本 USD ${r.cost} / 票 · ${["中转条件待核","缺直飞证明"].includes(r.transfer)?"直飞未证实":r.transfer==="全程直飞有据"?"直飞有据，舱位未确认":r.transfer}</p>`:null}
    ${mayCheck?
      button(recheck?"本人重新核价":"确认核价","buy","primary","buy.check","check"):null}
    ${commissioned&&r.checked&&s.me.actions.includes("draft.save")?button("起草受托售价","draft-open","primary",r.link,"file"):null}
    ${!job&&!s.method?.full_price&&r.checked&&s.me.actions.includes("draft.save")&&(s.me.role==="lead"||s.q.owner_id===s.me.id)?button("起草报价","draft-open","primary",r.link,"file"):null}
    ${s.requires_review?reviewLink(s):!job&&!s.method?.self_buy&&s.me.role!=="sales"&&r.checked&&s.me.actions.includes("buy.select")&&!r.selected?button("选用方案","buy","primary","buy.select","check"):null}
    </div>
  </section>`;
}
function more(s,r){
  const columns=s.catalog.topics.compare.fields;
  function value(v,unit){
    if(v==null||v==="")return "—";
    if(typeof v==="boolean")return v?"是":"否";
    if(Array.isArray(v))return v.map(x=>value(x,"")).join("、")||"无";
    if(typeof v==="object")return "见关联原件";
    return String(v)+(unit?" "+unit:"");
  }
  return h`<details class="offer-fields"><summary>查看全部回价字段</summary>
    <p>初步计价只用于核算费用。是否直飞请看中转核对，本方案为「${r.transfer}」。</p>
    ${facts(Object.entries(columns).map(([key,meta])=>[meta.label,value(r[key],meta.unit)]))}
  </details>`;
}
function terms(s,r){
  return h`<section data-panel="terms" data-code="${r.code}" class="panel space">
    <h2>回价依据 · ${r.code}</h2><pre class="wrap">${r.terms}</pre>
    ${button("定位原件","source-go","text",r.link,"file")}
    ${r.transfer_sources.map(ref=>{
      const source=s.docs.find(d=>d.id===ref.link&&d.version===ref.link_version&&d.sha===ref.sha);
      return h`<div class="proof"><h3>${ref.verdict}</h3>
        <small>补证 v${ref.link_version} · ${ref.sha.slice(0,12)}</small>
        ${source?h`<pre class="wrap">${source.body}</pre>
          ${button("定位补证","source-go","text",source.id,"file")}`:h`<p>补证版本已变化，请刷新。</p>`}</div>`;
    })}${more(s,r)}</section>`;
}
export function compare(s,view=standard){
  const rows=shown(s,view);
  const selected=rows.find(r=>r.link===s.rate)||rows[0];
  if(!s.rates.length&&s.candidates?.length)return null;
  if(!s.rates.length)return h`<section class="panel empty procurement-empty"><h2>尚未关联回价</h2><p>由采购核对已有的供应商资料并关联原件。</p>${button("查看原件","tab","","sources")}</section>`;
  const panels={offers:()=>offers(s,view,rows,selected),costs:()=>selected?costs(s,selected):null,
     terms:()=>selected?terms(s,selected):null};
  return h`<div class="split procurement">${panels.offers()}<aside>${view.panels.filter(k=>k!=="offers").map(k=>panels[k]())}</aside></div>`;
}
export function buyForm(s,name){
  const r=focused(s);
  return h`<form data-buy="${name}" data-link="${r.link}"><p class="hint">${s.q.reference} · ${r.supplier} · ${r.code} · USD ${r.cost} / 票</p>
    ${name==="buy.check"?h`${weightNote(s.billing?.[r.link])}<p class="preview-purpose">这份运价适用于本票吗？按计费重量算运费，每票另加一次安检费。确认后只记录本方案成本，不代表已交回或预订舱位。</p>
      ${facts([["计费重",r.chargeable+" kg"],["运费",r.per_kg+" × "+r.chargeable+" = "+r.freight],["安检费",r.security+" / 票"],["中转核对",r.transfer],["供应商回价有效至",stamp(r.valid_before,true)+" 前（上海）"]])}`:null}
    ${reasonInput("办理原因",name==="buy.check"?"依据 "+r.code+" 原件，按本票计费重和每票安检费核价。":"")}<footer><button class="primary">预览变化</button></footer></form>`;
}
