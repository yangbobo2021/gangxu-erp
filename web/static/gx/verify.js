// SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
import {h,$,button,field,api,modal,pick,fieldIssue} from "./ui.js";
import {columns,transferLabel} from "./inquiry.js";

const attributes=["route","service","cargo","boxes","gross_kg","volume_cbm","ready_at","preference"];
const valueOf=(q,key)=>key==="ready_at"?q[key].slice(0,16):q[key];
const format=(key,value)=>["boxes","gross_kg","volume_cbm"].includes(key)?Number(value):value;
export function tools(s,m) {
  if(!(s.me.role==="lead"||s.q.owner_id===s.me.id))return null;
  if(m.category==="reply"&&!s.q.replied_at)return button("登记历史回复","verify-form","primary",m.id);
  if(m.category!=="client")return;
  const check=s.party&&!s.party.confirmed;
  return h`${check?h`<p class="hint caution">要确认中转条件或采信客户的更改，先核实联系人有更改权。
    ${button("先核实客户与付款方","tab","primary","summary")}</p>`:null}
    ${button("逐项核实","verify-form",check?"":"primary",m.id,"check")}`;
}
export async function reviewForm(s,id,group=null){
  const doc=s.docs.find(x=>x.id===id);
  const q=s.q,receipt=doc.category==="reply";
  const op=receipt?"inquiry.reply":"inquiry.verify";
  const hits=receipt?[]:(await api("observations",{inquiry:q.id,link:id})).observed;
  const run=s.extractions?.[id];
  const suggestion=run?.state==="ready"?run.id:"";
  const keys=group?attributes.filter(k=>group.includes(k)).sort((a,b)=>Number(b==="preference")-Number(a==="preference")):attributes;
  const preference=keys.includes("preference");
  const unique=key=>Array.from(new Set(hits.filter(x=>x.field===key).map(x=>x.value)));
  const policy=preference?h`<section class="transfer-choice">
    ${group?h`<strong>客户原话「${q.preference}」</strong><p>选择中转条件会同时采信这句原话。核实前可以修改。</p>`:null}
    ${pick("中转条件","transfer_policy",[["","暂不核实"],["prefer_direct",transferLabel("prefer_direct")],["no_transfer",transferLabel("no_transfer")],["clarify","仅记录原话，待客户澄清"]],"")}
    <small>${group?"":"请填写并采信本次来件中的客户原话。"}直达优先可以比较备选航线，不代表客户同意中转。只说不能换机、不能经停或只限制某一段时，先选待澄清。</small>
    </section>`:null;
  modal(receipt?"登记已有回复":"核实运输要求",h`<form data-review="${op}" data-group="${!!group}" data-link="${id}" data-suggestion="${suggestion}">
   <p class="hint">${q.reference} · ${doc.subject||doc.filename} · ${receipt?"仅记历史，不会发送消息。":"每一项均须由你确认，保留原始证据。"}</p>
   ${!receipt&&s.docs.length>1?h`<p>这里只核对上面这封来信及附件。其他来信请回「客户原件」逐封核对。遇到不同数值，请先找出客户最终确认的依据。</p>`:null}
   ${doc.thread_notice?h`<p class="hint caution">关联待核 · ${doc.thread_notice}</p>`:null}
   ${group?policy||h`<p class="preview-purpose">核对这份来信中的 ${keys.length} 项。其他已核实的内容不变。</p>`:null}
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
    ${!group?policy:null}
    ${q.holds.some(h=>h.fields.includes("pricing"))?h`<label class="resume-pricing"><input type="checkbox" name="resume_pricing">核实本票较新原件已明确允许继续</label>`:null}
    <label>冲突核实依据（有差异时填写）<input name="resolution" placeholder="核对了哪份更正或哪项凭据"></label>
   `}
   ${field("办理原因","reason",group?"对照本次客户来件核实所选内容。":"")}
   <footer><button class="primary">预览变化</button></footer></form>`);
  if(group&&preference){
    const f=$("#sheet form[data-review]");
    const {transfer_policy:choice,d_preference:decision}=f.elements;
    choice.addEventListener("change",()=>{
      if(choice.value)decision.value="accept";
      if(!choice.value&&decision.value==="accept")decision.value="";
    });
    decision.addEventListener("change",()=>{if(decision.value!=="accept")choice.value="";});
  }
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
  if(!accept.length&&!reject.length&&!data.resume_pricing){
    if(f.dataset.group==="true"&&f.elements.transfer_policy){
      return fieldIssue(f.elements.transfer_policy,"请先选中转条件，或在下方核对登记值。不确定能否中转时，可选待客户澄清。");
    }
    return fieldIssue(f.querySelector(".verify-row select"),"请先选择要核实的资料，并说明是否采用登记值。");
  }
  if(data.transfer_policy)common.transfer_policy=data.transfer_policy;
  if(f.dataset.group==="true"&&accept.includes("preference")&&!data.transfer_policy){
    return fieldIssue(f.elements.transfer_policy,"请先根据客户原话选择中转条件。如果还需向客户确认，请选待客户澄清。");
  }
  if(data.resume_pricing)common.resume_pricing=true;
  return {...common,accept,reject,patch,resolution:data.resolution||null,suggestion:f.dataset.suggestion||null};
}
