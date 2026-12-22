// SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
import {h,$,button,api,usageText} from "./ui.js";
import {columns} from "./inquiry.js";
const label=k=>({origin:"起运地",destination:"目的地",...columns})[k]||k;
export const busy=r=>["queued","running"].includes(r?.state);
export function extraction(s,doc){
  if(!s.me.skills.includes("extract")||doc.category!=="client")return null;
  const run=s.extractions?.[doc.id];
  const result=run?.result;
  return h`<div class="extraction" data-run="${run?.id||""}" data-state="${run?.state||"idle"}">
    <div class="between"><h3>助手提取</h3>${busy(run)?h`<span class="flag">处理中</span>`:button("提取候选","extract","",doc.id,"spark")}</div>
    <p role="status">${run?.detail||"仅核对本封来件与附件，不更改询价。"}</p>
    ${run?.invocation?h`<small>${run.invocation.model} · ${usageText(run.invocation)} · 记录 ${run.id.slice(0,8)}</small>`:null}
    ${result?h`
      ${Object.entries(result.conflicts).map(([k,values])=>h`<p class="late">${label(k)}存在冲突　${values.join(" / ")}</p>`)}
      ${result.items.map((item,n)=>button(h`<b>${label(item.field)}</b><span>${item.value}</span><small>${item.source==="body"?"正文":"附件 P"+item.page}</small>`,"locate","candidate",n))}
      ${result.invalid.length?h`<p class="late">${result.invalid.length} 项未通过原文校验，请手工核实。</p>`:null}
      ${result.missing.length?h`<small>未提取　${result.missing.map(label).join("、")}</small>`:null}
    `:null}
  </div>`;
}
export function locate(s,index){
  const element=$(".original");
  const item=s.extractions[element.dataset.origin].result.items[index];
  const target=item.source==="body"?$("[data-section=body]"):$("[data-part='"+Number(item.source.slice(1))+"'] pre");
  if(target.closest("details"))target.closest("details").open=true;
  const raw=target.textContent;
  const offset=raw.indexOf(item.quote);
  if(offset<0)throw new Error("当前原文已变化，请重新核对。");
  const mark=document.createElement("mark");
  mark.textContent=item.quote;
  target.replaceChildren(raw.slice(0,offset),mark,raw.slice(offset+item.quote.length));
  mark.scrollIntoView({block:"center"});
}
export async function requestExtraction(s,link,render){
  const identity=s.me.id,q=s.q.id;
  let run=await api("assist",{key:crypto.randomUUID(),intent:"extract",inquiry:q,link});
  while(s.me?.id===identity && s.q?.id===q) {
    s.extractions[link]=run;
    if(s.tab==="sources")render();
    if(!busy(run))break;
    await new Promise(resolve=>setTimeout(resolve,750));
    run=await api("progress",{id:run.id});
  }
}
