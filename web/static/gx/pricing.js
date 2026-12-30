// SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
import {h,button,stamp,field,facts,modal} from "./ui.js";

import {transferLabel} from "./inquiry.js";
import {reviewLink,routeDuty} from "./handoff.js";
function source(s,label,id,version){
  if(s.docs.some(d=>d.id===id&&d.version===version))return button(label,"source-go","",id,"file");
  return h`<a href="/api/original/${id}/0" download>下载历史${label} · v${version}</a>`;
}
const delta=(d,key)=>d.delta[key]==null?"":(Number(d.delta[key])>0?"+":"")+Number(d.delta[key]).toFixed(2);
// Use the signed differences from the approved comparison, never recalculate a price in the view.
export function changes(values){
  const labels={gross_kg:"毛重",chargeable:"计费重",cost:"成本",sale:"售价",profit:"预计毛利"};
  return Object.entries(values).map(([key,value])=>{
    const field=labels[key]||key;
    if(Number(value)===0)return h`<div>${field}不变</div>`;
    const kg=key==="gross_kg"||key==="chargeable",absolute=String(value).replace(/^-/,"");
    const amount=kg?Number(absolute)+" kg":absolute+" USD";
    return h`<div>${field}${Number(value)<0?"减少":"增加"} ${amount}</div>`;
  });
}
export function editor(s,id,inline=false){
  const rate=s.rates.find(r=>r.link===id);
  const remembered=s.working?.link===id?s.working:null;
  return h`<form data-draft="draft.save" data-link="${id}" data-revision="${s.desk.revision}" data-basis="${s.desk.basis}">
    <p class="hint">${s.q.reference} · ${rate.code} · 采购总成本 USD ${rate.cost}</p>
    ${field("对客总额（USD）","sale",remembered?.sale||"","number",h`step="0.01" min="0.01"`)}
    ${field("拟定有效截止 · 上海","valid_before",remembered?.valid_before||"","datetime-local")}
    <p>采购回价在 ${stamp(rate.valid_before,true)} 前有效。</p>
    ${field("办理原因","reason",remembered?.reason||"")}
    ${inline?h`<div class="error" role="alert"></div>`:null}
    <footer>${inline?[button("清空预填","discard","text"),button("同步手改","sync")]:null}<button class="primary">预览变化</button></footer></form>`;
}
export function choose(s,id){
  const d=s.drafts.find(x=>x.id===id);
  return h`<form data-draft="buy.select" data-link="${d.link}" data-target="${d.id}" data-version="${d.version}">
    <p class="hint">只选 ${d.code} · 草稿第 ${d.sequence} 版 · USD ${d.sale}。不会对外发送。</p>
    ${field("选用原因","reason")}
    <footer><button class="primary">预览变化</button></footer>
  </form>`;
}
export function params(s,f){
  const data=Object.fromEntries(new FormData(f));
  if(f.dataset.target)Object.assign(data,{draft:f.dataset.target,draft_version:Number(f.dataset.version)});
  if(data.valid_before)data.valid_before+=":00+08:00";
  if(f.dataset.draft==="draft.save")data.opened={revision:Number(f.dataset.revision),basis:f.dataset.basis};
  return {id:s.q.id,version:s.q.version,link:f.dataset.link,...data};
}
export function drafts(s){
  const chosen=s.drafts.find(d=>d.id===s.draft)||s.drafts[0];
  if(!chosen)return h`<section class="panel empty"><h2>还没有内部草稿</h2><p>销售可根据采购核实的回价保存内部方案。</p>${button("打开比选","tab","","compare")}</section>`;
  const compare=chosen.current&&s.requires_review&&s.review_state==="rates"&&s.q.owner_id===s.me.id;
  return h`<div class="split drafts">
    <section class="panel space">
      <div class="between"><h2>草稿与历史 · ${s.drafts.length}</h2><span class="rev">USD</span></div>
      <div class="draft-receipt" role="status" data-draft-id="${chosen.id}"></div>
      ${s.commissioned?.includes(chosen.id)?h`<div class="draft-next">${button("带回核价与售价","tab","primary","compare")}<small>已存本稿，尚未交回。请核对本次费用和要交回的售价版本。</small></div>`:null}
      ${compare?h`<div class="draft-next">${reviewLink(s)}<small>可先比较，只选一份交同事判断。打开不会提交。</small></div>`:null}
      ${s.drafts.map(d=>h`<button class="draft-row" aria-pressed="${String(d.id===chosen.id)}" data-act="draft" data-id="${d.id}" data-code="${d.code}">
        <span><b>${d.code} · 第 ${d.sequence} 版</b><small>计费重 ${d.chargeable} kg · ${stamp(d.created,true)}</small></span>
        <span><b>${d.sale}</b><small>预计毛利 ${d.profit}</small></span>
        <span class="flag ${d.current?"":"amber"}">${!d.current?"已失效":d.selected?"已选用":"内部草稿"}</span></button>`)}
      <div class="between minor-title"><h2>${chosen.current?"客户版校对":"历史正文 · 已失效"}</h2><small>仅供内部使用</small></div>
      ${chosen.transfer_policy&&chosen.transfer?h`<p class="hint route-duty">${chosen.code} · 第 ${chosen.sequence} 版　${routeDuty({transfer_policy:chosen.transfer_policy,owner:s.q.owner},chosen)}</p>`:null}
      ${!chosen.current?h`<p class="hint caution archived-copy"><b>已失效，不能沿用</b> · 当时毛重 ${Number(chosen.gross_kg)} kg · 计费重 ${chosen.chargeable} kg。以下保留当时的原文和拟定日期，不能用于当前报价。</p>`:null}
      <pre class="wrap customer-copy">${chosen.customer_text}</pre>
    </section>
    <aside class="panel space" data-draft="${chosen.id}" data-version="${chosen.version}" data-sequence="${chosen.sequence}">
      <h2>${chosen.code} · 第 ${chosen.sequence} 版</h2>
      ${!chosen.current?h`<p class="hint caution">仅保留历史。查看当前回价并重新核实后再起草。</p>`:null}
      <div class="price"><small>预计毛利 · USD</small><strong>${chosen.profit}</strong><span>　${chosen.margin_pct}%</span></div>
      ${facts([["对客售价",chosen.sale],["总成本",chosen.cost],["运费 / 安检",chosen.freight+" / "+chosen.security],
        ["中转条件",chosen.transfer_policy?transferLabel(chosen.transfer_policy):"旧稿未记录"],["回价条款",chosen.transfer],
        ["有效至",stamp(chosen.valid_before,true)+" 前"],["依据","要求 v"+chosen.version_basis+" · 核价 v"+chosen.check_version],
        ["负责人",chosen.owner],["待核实",chosen.pending.join("、")]])}
      ${chosen.delta.cost?h`<div class="diff"><h3>较上一版 · USD</h3>${facts([["成本变化",delta(chosen,"cost")],["毛利变化",delta(chosen,"profit")]])}</div>`:null}
      <div class="actions">
        ${!chosen.current?button("按当前资料核对运价","tab","","compare"):s.requires_review?(compare?null:reviewLink(s)):!chosen.selected&&s.me.actions.includes("buy.select")?button("选用此稿","choose","primary",chosen.id,"check"):null}
        ${source(s,"核对依据",chosen.link,chosen.link_version)}
        ${chosen.transfer_sources.map(ref=>source(s,"直飞补证",ref.link,ref.link_version))}
        ${button("查看回执","draft-trail","text",chosen.id)}
      </div>
    </aside></div>`;
}
export function trail(events){
  modal("草稿回执",h`${events.map(e=>h`<section><h3>${e.action==="draft.save"?"保存内部草稿":"选用草稿"} · ${e.actor}</h3>
    ${facts([["业务时间",stamp(e.at,true)],["原因",e.reason],["回执",e.receipt],["原件指纹",e.after.source_sha]])}</section>`)}`);
}
