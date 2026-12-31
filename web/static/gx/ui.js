// SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
// Only tagged, escaped fragments can be nested. Model or user strings never become markup.
class Fragment {
  constructor(value) { this.value = value; }
  toString() { return this.value; }
}
function encode(value) {
  if (value instanceof Fragment) return value.value;
  if (Array.isArray(value)) return value.map(encode).join("");
  if (value == null || value === false) return "";
  return String(value).replace(/[&<>"']/g, s => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[s]);
}
export const h = (strings,...args) => new Fragment(strings.reduce((v,s,i)=>v+s+encode(args[i]),""));
export const $ = (selector, root=document) => root.querySelector(selector);
export const roles = {duty:"值班客服",sales:"销售",buy:"采购",ops:"操作",lead:"主管",finance:"财务"};
export const titleOf = {
  "intake.import":"补入客户原件","intake.confirm":"确认来件资料",
  "draft.submit":"指定内部稿送选","draft.respond":"办理选稿交接",
  "buy.request":"请同事核价","buy.respond":"办理核价协助",
  "inquiry.verify":"逐项核实","inquiry.reply":"登记历史回复","draft.save":"保存内部草稿","buy.check":"核价","buy.select":"选用方案","party.confirm":"核实客户与付款方","mail.link":"关联来件","mail.unlink":"纠正关联","inquiry.register":"登记询价","inquiry.accept":"接手","inquiry.assign":"派发",
  "inquiry.decline":"退回","inquiry.correct":"更正毛重","team.suspend":"离岗与替补"
};
const icons={
  mail:"M3 5h18v14H3z M3 6l9 7 9-7",
  plus:"M12 5v14 M5 12h14",
  close:"M6 6l12 12 M6 18L18 6",
  chevron:"m9 6 6 6-6 6",
  search:"M16 16l5 5 M18 10a8 8 0 1 1-16 0 8 8 0 1 1 16 0",
  time:"M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M12 6v6l4 2",
  check:"m5 12 5 5 9-10",
  plane:"m2 10 19-7-7 19-4-8-8-4z M10 14 21 3",
  people:"M3 20v-2q0-5 6-5t6 5v2M13 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0M17 4q5 3 0 6M18 14q4 1 3 6",
  back:"m11 5-7 7 7 7 M4 12h16",
  exit:"M10 4H4v16h6 M9 12h12m-5-5 5 5-5 5",
  sync:"M4 10a8 8 0 0 1 15-2l2 2 M21 5v5h-5 M20 14a8 8 0 0 1-15 2l-2-2 M3 19v-5h5",
  stack:"m3 7 9-4 9 4-9 4-9-4z M3 12l9 4 9-4 M3 17l9 4 9-4",
  spark:"M12 3q0 9-9 9 9 0 9 9 0-9 9-9-9 0-9-9z M19 2v5 M16.5 4.5h5",
  file:"M14 3H5v18h14V8l-5-5z M14 3v5h5 M9 13h6 M9 17h4",
  more:"M5 12h1 M11.5 12h1 M18 12h1"
};
export const usageText=u=>Number.isInteger(u?.tokens)?u.tokens+" tokens":"用量待核";
export const icon=(name,size=18)=>h`<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linejoin="round" stroke-linecap="round"><path d="${icons[name]}"/></svg>`;
export const brand=()=>h`<span class="brand"><img src="/assets/gx/mark.svg" width="36" height="36" alt=""><b>港序<small>演练</small></b> <span>GANGXU</span></span>`;
// Business timestamps are supplied in Shanghai time, independent of the device zone.
export function shanghai(ms){
  return new Date(ms+8*3600000).toISOString().slice(0,16);
}
export function suggestedTime(at,minutes,before){
  const now=Date.parse(at), end=Date.parse(before);
  const limit=end>now+60000?end:Infinity;
  return shanghai(Math.min(now+minutes*60000,limit));
}
export const stamp=(value,day=false)=>value ? value.slice(day?5:11,16).replace("T"," ") : "—";
export const button=(label,doIt,cls="",data="",symbol="")=>h`<button type="button" class="${cls}" data-act="${doIt}" data-id="${data}">${symbol?icon(symbol):""}${label}</button>`;
export const avatar=(person)=>h`<span class="avatar" aria-hidden="true">${person?.slice(-1)}</span>`;
export const field=(label,name,value="",type="text",extra="")=>h`<label>${label}<input name="${name}" type="${type}" value="${value}" required ${extra}></label>`;
// Match Text in core.contracts. Do not truncate a pasted condition or count a surrogate pair twice.
const reasonSize=text=>Array.from(text.trim()).length;
const limitText=n=>n+" / 240 字";
export function reasonInput(label,value,handback=false){
  return h`<div class="reason-input">${field(label,"reason",value,"text",h`aria-describedby="reason-count"`)}
    ${handback?h`<p class="reason-preview" aria-hidden="true" hidden>说明全文 · <span class="reason-full">${value}</span></p>`:null}
    <small id="reason-count">${limitText(reasonSize(value))}</small>
    ${button("展开编辑"+label,"expand-reason","text")}</div>`;
}
document.addEventListener("input",e=>{
  const counter=e.target.closest(".reason-input")?.querySelector("#reason-count");
  if(counter){
    const n=reasonSize(e.target.value);
    counter.textContent=limitText(n);
    counter.classList.toggle("late",n>240);
    showOverflowReason();
  }
});
function showOverflowReason(){
  const box=$("#sheet .reason-preview");
  if(!box)return;
  const field=box.parentElement.querySelector("[name=reason]");
  box.querySelector(".reason-full").textContent=field.value;
  box.hidden=field.tagName!=="INPUT"||field.scrollWidth<=field.clientWidth+1;
}
window.addEventListener("resize",showOverflowReason);
export function checkReason(form){
  const entry=form.querySelector(".reason-input [name=reason]");
  if(!entry)return true;
  const n=reasonSize(entry.value);
  if(n&&n<=240)return true;
  fieldIssue(entry,n?"超过 "+(n-240)+" 个字，请精简后再预览。":"请填写办理依据或原因。");
  return false;
}
export function pick(label,name,options,selected) {
  return h`<label>${label}<select aria-label="${label}" name="${name}">${options.map(([v,s])=>h`<option value="${v}" ${v==selected?"selected":""}>${s}</option>`)}</select></label>`;
}
export const facts=(values)=>h`<dl class="facts">${values.map(([k,v])=>h`<div><dt>${k}</dt><dd>${v??"—"}</dd></div>`)}</dl>`;
export async function api(path,body={}) {
  const token=document.cookie.match(/(?:^|; )gx_r0_csrf=([^;]+)/)?.[1]||"";
  const r=await fetch("/api/"+path,{method:"POST",credentials:"same-origin",
    headers:{"X-CSRFToken":token,"Content-Type":"application/json"},body:JSON.stringify(body)});
  const payload=await r.json().catch(()=>({detail:"连接中断或会话失效，请刷新后核对。"}));
  if(!r.ok) throw Object.assign(new Error(payload.detail||"未能完成请求，请重试。"),{status:r.status});
  if(path.startsWith("actions/")&&path.endsWith("/commit"))document.dispatchEvent(new Event("work-changed"));
  return payload;
}
let timeout;
export function clearNotice(){
  clearTimeout(timeout);
  const n=$("#notice");
  n.classList.remove("show","result");
  n.textContent="";
}
export function notify(message,receipt="") {
  const n=$("#notice");
  n.classList.toggle("result",Boolean(receipt));
  if(receipt)message+=" · 回执 "+receipt.slice(0,8);
  n.textContent=message;
  n.classList.add("show");
  clearTimeout(timeout);
  // Inline receipts occupy space. Keep them until navigation or the next result so
  // buttons do not move under a user's finger. Transient overlays never take up space.
  if(!receipt)timeout=setTimeout(clearNotice,4400);
}
// A pending action disables its own button. Remember it before the browser drops focus.
let lastButton=null;
document.addEventListener("click",event=>{
  if(!$("#sheet").open)lastButton=event.target.closest("button");
},true);
function scrollHint(){
  const dialog=$("#sheet"),hint=$(".sheet-more",dialog);
  if(!dialog.open||!hint)return;
  hint.hidden=dialog.scrollHeight<=dialog.clientHeight+1;
  hint.style.visibility=dialog.scrollTop+dialog.clientHeight>=dialog.scrollHeight-2?"hidden":"visible";
}
const sheetSize=new ResizeObserver(scrollHint);
$("#sheet").addEventListener("scroll",scrollHint);
$("#sheet").addEventListener("close",()=>{
  if($("#sheet").open)return;
  sheetSize.disconnect();
  if(lastButton?.isConnected&&document.activeElement===document.body)lastButton.focus();
  lastButton=null;
});
export function modal(title,inner) {
  const dialog=$("#sheet");
  dialog.innerHTML=h`<header><h2 id="title">${title}</h2><small class="sheet-more" hidden>向下查看 ↓</small>${button("","close","icon-button","","close")}</header>
    <div class="inner">${inner}<div class="error" role="alert"></div></div>`;
  $("[data-act=close]",dialog).setAttribute("aria-label","关闭");
  if (!dialog.open) dialog.showModal();
  showOverflowReason();
  dialog.scrollTop=0;
  sheetSize.disconnect();
  sheetSize.observe(dialog);
  sheetSize.observe($(".inner",dialog));
  scrollHint();
}

// Keep native validation rules, but explain the first problem at its field in the desk language.
function clearFieldIssue(field){
  if(!field.dataset?.issue)return;
  document.getElementById(field.dataset.issue)?.remove();
  field.removeAttribute("aria-invalid");
  field.removeAttribute("aria-errormessage");
  delete field.dataset.issue;
}
let issueSequence=0;
document.addEventListener("invalid",e=>{
  const field=e.target, form=field.form;
  if(!form||!field.closest("#sheet,#app"))return;
  e.preventDefault();
  if(form.querySelector("input:invalid,textarea:invalid,select:invalid")!==field)return;
  const name=field.getAttribute("aria-label")||field.labels?.[0]?.firstChild?.textContent?.trim();
  const message=field.type==="datetime-local"?"请补全可用的日期和时间，按上海时间填写。":
    field.name==="reason"?"请写明依据或原因，接手的同事需要知道为什么这样处理。":
    field.validity.valueMissing&&name?"请补全「"+name+"」。":"请检查这里的内容和格式。";
  fieldIssue(field,message);
},true);

export function fieldIssue(field,message){
  clearFieldIssue(field);
  const note=document.createElement("small");
  note.className="field-error";
  field.dataset.issue=note.id="field-issue-"+(++issueSequence);
  note.setAttribute("role","alert");
  note.textContent=message;
  field.setAttribute("aria-invalid","true");
  field.setAttribute("aria-errormessage",note.id);
  (field.closest("label")||field).after(note);
  field.focus();
  field.scrollIntoView({block:"center"});
}
document.addEventListener("input",e=>clearFieldIssue(e.target));

export function original(s,id,caption=""){
  const doc=s.docs.find(x=>x.id===id);
  if(!doc)return h`<p>当前无权查看或没有匹配原件，请重新核实。</p>`;
  return h`<div class="decision-original"><b>${doc.subject}</b><small>${stamp(doc.received_at,true)} · ${doc.sender}</small>
    <pre>${doc.body}</pre>
    ${doc.parts.map(part=>h`<details><summary>${part.name} · 核对附件</summary>
      <pre>${part.text}</pre><a download href="/api/original/${doc.id}/${part.number}">下载此附件</a></details>`)}
    <a download href="/api/original/${doc.id}/0" aria-description="${caption}">下载邮件原件${caption?" · "+caption:""}</a></div>`;
}
