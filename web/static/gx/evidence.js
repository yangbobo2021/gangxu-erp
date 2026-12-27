// SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
import {h,button,icon,field,pick,stamp} from "./ui.js";

import {tools} from "./verify.js";
import {extraction} from "./extract.js";
const categories={client:"客户来件",auto:"自动回执",forward:"内部转发",reply:"历史回复",supplier:"供应商资料"};
export const freeSlots=s=>s.me.sources.filter(item=>!s.docs.some(m=>m.filename===item.name));
const link=(id,no,label)=>h`<a href="/api/original/${id}/${no}" download>${icon("file",16)} ${label}</a>`;

function pendingArticle(s,doc){
  const {sha,start,end}=doc.fragment;
  const body=[...doc.body];
  return h`<article class="original" data-origin="${doc.id}" data-sha="${sha}">
    <h3>${doc.subject}</h3><p>待核补件 · ${stamp(doc.received_at,true)} 上海</p>
    <p class="hint caution">本次指向 ${s.q.reference}，尚未关联或采信。已暂停旧依据。</p>
    <pre data-section="body">${body.slice(0,start).join("")}<mark>${body.slice(start,end).join("")}</mark>${body.slice(end).join("")}</pre>
    <div class="actions"><a href="/api/intake-original/${doc.id}/0" download>${icon("file",16)} 下载原始邮件</a>
      <a href="/inbox/${s.intake_id}">去主动收件核对</a></div>
    <details><summary>核对指纹</summary><p>SHA-256　${sha}</p></details>
  </article>`;
}

function replyCheck(s){
  const q=s.q;
  if(q.owner_id!==s.me.id)return;
  const sent=s.docs.filter(d=>d.category==="reply");
  const due=q.promise_due||q.due_at;
  const selected=s.drafts?.some(x=>x.current&&x.selected);
  return h`<div class="hint reply-check">
    <b>${q.replied_at?"已登记首次回复 · "+stamp(q.replied_at,true):"未登记首次回复"}</b>
    <span> · ${q.owner} · ${q.replied_at?"承诺反馈":"首次回复"} ${Date.parse(due)<=Date.parse(s.me.at)?"已超时，原定 ":"截止 "}${stamp(due,true)}（上海）</span>
    <p>${q.replied_at?"请核对回复原件，并按承诺跟进。":sent.length?
      "我方历史回复 "+sent.length+" 份。请核对原件后再登记，客户来信不算我方回复。":
      "本票可见原件中未找到历史回复。客户来信不算我方回复。"+(selected?"内部选用已完成，演练到此结束。请保留未登记。":"没有凭据请保留未登记，回本票继续内部办理。")}</p>
    <small>仅供演练，不要联系真实客户。</small>
    <div class="actions">${!q.replied_at&&sent.length&&s.selectedDoc!==sent[0].id?
      button("查看我方历史回复","select-doc","primary",sent[0].id):null}
      ${button("回到本票概览","tab","text","summary")}</div></div>`;
}

// A newly linked rate must not displace the customer's correction on initial entry.
function initialLetter(docs){
  const last=docs.at(-1);
  if(last?.category!=="supplier")return last;
  return docs.filter(d=>d.category==="client").sort((a,b)=>Date.parse(b.received_at)-Date.parse(a.received_at))[0]||last;
}

function documentLabel(m){
  if(!m.sha||m.filename!==m.sha.slice(0,12)+".eml")return m.filename;
  return m.subject||"无主题邮件";
}

export function revealLetter(){
  const nav=document.querySelector("#work .doc-nav"),chosen=nav?.querySelector(".chosen");
  if(!chosen)return;
  // Move the file strip only. Keep the page and the letter at the reader's position.
  const strip=nav.getBoundingClientRect(),item=chosen.getBoundingClientRect();
  if(item.left<strip.left||item.right>strip.right)nav.scrollLeft+=item.left-strip.left+(item.width-strip.width)/2;
  if(item.top<strip.top||item.bottom>strip.bottom)nav.scrollTop+=item.top-strip.top+(item.height-strip.height)/2;
}

export function evidence(s) {
  const pending=s.pendingSource;
  const isPending=pending&&s.selectedDoc===pending.id;
  const current=isPending?pending:s.docs.find(d=>d.id===s.selectedDoc)||initialLetter(s.docs)||pending;
  const canEdit=s.me.sources.some(slot=>slot.name===current?.filename);
  return h`<section class="panel space">
    ${replyCheck(s)}
    <div class="between"><h2>关联原件 · ${s.docs.length}</h2>
    ${freeSlots(s).length?button("关联来件","evidence-form","","mail.link","plus"):null}</div>
    ${current?h`<div class="doc-grid"><nav class="doc-nav" aria-label="选择本票原件">
      ${pending?h`<button class="${current.id===pending.id?"chosen":""}" aria-current="${current.id===pending.id?"true":"false"}" data-act="select-doc" data-id="${pending.id}">
        <span>待核补件 · ${stamp(pending.received_at,true)}</span><b>${pending.subject}</b></button>`:null}
      ${s.docs.map(m=>h`<button class="${current.id===m.id?"chosen":""}" aria-current="${current.id===m.id?"true":"false"}" data-act="select-doc" data-id="${m.id}">
        <span>${categories[m.category]} · ${stamp(m.received_at,true)}</span><b>${documentLabel(m)}</b>${m.thread_notice?h`<small class="late">关联待核</small>`:null}</button>`)}
      </nav>${current===pending?pendingArticle(s,pending):h`<article class="original" data-origin="${current.id}">
        <h3>${current.subject}</h3><p>${current.sender} · ${stamp(current.received_at,true)} 上海</p>
        ${current.thread_notice?h`<p class="hint caution">关联待核 · ${current.thread_notice}</p>`:null}
        ${tools(s,current)}
        ${current.reply_to?h`<p>直接回复　${current.reply_to}</p>`:null}
        <pre data-section="body">${current.body}</pre>
        ${link(current.id,0,"下载原始邮件")}
        ${current.parts.map(part=>h`<details class="part" data-part="${part.number}">
          <summary>${part.name} · 核对内容</summary><pre>${part.text}</pre>
          ${link(current.id,part.number,"下载附件")}<p>SHA-256　${part.sha}</p>
        </details>`)}
        ${extraction(s,current)}
        <details><summary>核对消息与指纹</summary><p>文件名　${current.filename}</p><p>消息标识　${current.message_id}</p>
          <p>根消息　${current.root}</p><p>SHA-256　${current.sha}</p></details>
        ${canEdit?button("纠正关联","evidence-form","text","mail.unlink"):null}
      </article>`}</div>`:h`<div class="empty">${icon("file",36)}<h3>当前没有可见原件</h3><p>只显示当前机构、角色与演练时点可见的来件。</p></div>`}
  </section>`;
}
export function evidenceForm(s,op){
  const d=s.docs.find(d=>d.id===s.selectedDoc)||s.docs.at(-1);
  return h`<form data-evidence="${op}"><p class="hint">${s.q.reference} · ${op==="mail.link"?"从演练收件箱选择一份已到件材料。":"只解除此单关联，原件及历史保留。"}</p>
   ${op==="mail.link"?pick("来件","filename",freeSlots(s).map(m=>[m.name,m.name+" · "+(m.category==="supplier"?m.title:categories[m.category])+" · "+stamp(m.at,true)])):h`<b>${d.filename}</b>
    <input type="hidden" name="id" value="${d.id}"><input type="hidden" name="version" value="${d.version}">`}
   ${field("关联原因","reason")}<footer><button class="primary">预览变化</button></footer></form>`;
}
