// SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
import {h,$,button,field,api,modal,pick} from "./ui.js";
import {columns,transferLabel} from "./inquiry.js";

const attributes=["route","service","cargo","boxes","gross_kg","volume_cbm","ready_at","preference"];
const valueOf=(q,key)=>key==="ready_at"?q[key].slice(0,16):q[key];
const format=(key,value)=>["boxes","gross_kg","volume_cbm"].includes(key)?Number(value):value;
export function tools(s,m) {
  if(!(s.me.role==="lead"||s.q.owner_id===s.me.id))return null;
  if(m.category==="reply"&&!s.q.replied_at)return button("登记历史回复","verify-form","primary",m.id);
  if(m.category==="client")return button("逐项核实","verify-form","primary",m.id,"check");
}
export async function reviewForm(s,id,group=null){
  const doc=s.docs.find(x=>x.id===id);
  const q=s.q,receipt=doc.category==="reply";
  const op=receipt?"inquiry.reply":"inquiry.verify";
  const hits=receipt?[]:(await api("observations",{inquiry:q.id,link:id})).observed;
  const run=s.extractions?.[id];
  const suggestion=run?.state==="ready"?run.id:"";
  const keys=group?attributes.filter(k=>group.includes(k)):attributes;
  const preference=keys.includes("preference");
  const unique=key=>Array.from(new Set(hits.filter(x=>x.field===key).map(x=>x.value)));
  modal(receipt?"登记已有回复":"核实运输要求",h`<form data-review="${op}" data-link="${id}" data-suggestion="${suggestion}">
   <p class="hint">${q.reference} · ${doc.subject||doc.filename} · ${receipt?"仅记历史，不会发送消息。":"每一项均须由你确认，保留原始证据。"}</p>
   ${doc.thread_notice?h`<p class="hint caution">关联待核 · ${doc.thread_notice}</p>`:null}
   ${group?h`<p class="preview-purpose">${preference&&keys.length===1?"请先对照原文，决定是否采信客户要求，再选择中转条件。这会影响可用的运价。":"只核对这封来信中的 "+keys.length+" 项。其他已核实的内容不变。"}</p>`:null}
   <details ${group?"open":""}><summary>核对来件和附件文字</summary><pre class="wrap">${doc.body}</pre>${doc.parts.map(p=>h`<pre class="wrap">${p.text}</pre>`)}</details>
   ${receipt?field("下次反馈期限 · 上海","promise_due","","datetime-local"):h`
    <div class="between verify-all"><h3>核对登记值</h3>${keys.length>1?button(group?"采信本组登记值":"全部标为采信","accept-all","text"):null}</div>
    ${keys.map(key=>{
      const seen=unique(key);
      const suggested=run?.result?.items.filter(i=>i.field===key).map(i=>i.value)||[];
      return h`<div class="verify-row">
        <label>${columns[key]}<input type="${key==="ready_at"?"datetime-local":"text"}" name="v_${key}" value="${format(key,valueOf(q,key))}" ${["route","service"].includes(key)?"readonly":""}></label>
        <select aria-label="${columns[key]}决定" name="d_${key}"><option value="">暂不核实</option><option value="accept">采信</option><option value="reject">拒绝</option></select>
        ${seen.length?h`<small class="${seen.length>1?"late":""}">原文数值　${seen.join(" / ")} ${seen.length>1?"· 有差异":""}</small>`:null}
        ${suggested.length?h`<small>模型候选　${suggested.join(" / ")}</small>`:null}</div>`;
    })}
    ${preference?h`${pick("中转条件","transfer_policy",[["","暂不核实"],["clarify","仅记录原话，待客户澄清"],["prefer_direct",transferLabel("prefer_direct")],["no_transfer",transferLabel("no_transfer")]],"")}
    <small>请在「客户原话」填入本次来件原文并采信。直达优先可比较中转方案，不代表客户同意中转。仅限制换机、经停或部分区段时，选择待客户澄清，原方案继续暂停。</small>`:null}
    ${q.holds.some(h=>h.fields.includes("pricing"))?h`<label class="resume-pricing"><input type="checkbox" name="resume_pricing">核实本票较新原件已明确允许继续</label>`:null}
    <label>冲突核实依据（有差异时填写）<input name="resolution" placeholder="核对了哪份更正或哪项凭据"></label>
   `}
   ${field("办理原因","reason")}
   <footer><button class="primary">预览变化</button></footer></form>`);
}
export function markAll(){
  $("#sheet").querySelectorAll(".verify-row select").forEach(el=>{if(!el.value)el.value="accept";});
}
export function reviewData(s,f){
  const data=Object.fromEntries(new FormData(f));
  const common={id:s.q.id,version:s.q.version,link:f.dataset.link,reason:data.reason};
  if(f.dataset.review==="inquiry.reply")return {...common,promise_due:data.promise_due+":00+08:00"};
  const accept=[],reject=[],patch={};
  for(const key of attributes){
    if(!f.elements["d_"+key])continue;
    const decision=data["d_"+key],raw=data["v_"+key].trim();
    if(decision==="accept")accept.push(key);
    if(decision==="reject")reject.push(key);
    if(String(format(key,valueOf(s.q,key)))!==raw){
      if(decision!=="accept")throw new Error("修改了"+columns[key]+"，请明确是否采信。");
      patch[key]=key==="ready_at"?raw+":00+08:00":key==="boxes"?Number(raw):raw;
    }
  }
  if(data.transfer_policy)common.transfer_policy=data.transfer_policy;
  if(data.resume_pricing)common.resume_pricing=true;
  return {...common,accept,reject,patch,resolution:data.resolution||null,suggestion:f.dataset.suggestion||null};
}
