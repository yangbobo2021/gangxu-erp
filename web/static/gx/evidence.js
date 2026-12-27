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

export function evidence(s) {
  const pending=s.pendingSource;
  const isPending=pending&&s.selectedDoc===pending.id;
  const current=isPending?pending:s.docs.find(d=>d.id===s.selectedDoc)||s.docs.at(-1)||pending;
  const canEdit=s.me.sources.some(slot=>slot.name===current?.filename);
  return h`<section class="panel space">
    ${s.q.owner_id===s.me.id?h`<div class="hint reply-check">
      <b>${s.q.replied_at?"已登记首次回复 · "+stamp(s.q.replied_at,true):"未登记首次回复"}</b>
      <p>${s.q.replied_at?"请核对回复原件，并按承诺跟进。":"请先核对本票联系记录。收到客户来信不等于已回复。只有已有真实回复记录时，才能从相应的历史回复原件登记。"}</p>
      <small>本次练习不对外发送，不要联系真实客户。</small></div>`:null}
    <div class="between"><h2>关联原件 · ${s.docs.length}</h2>
    ${freeSlots(s).length?button("关联来件","evidence-form","","mail.link","plus"):null}</div>
    ${current?h`<div class="doc-grid"><nav class="doc-nav">
      ${pending?h`<button class="${current.id===pending.id?"chosen":""}" data-act="select-doc" data-id="${pending.id}">
        <span>待核补件 · ${stamp(pending.received_at,true)}</span><b>${pending.subject}</b></button>`:null}
      ${s.docs.map(m=>h`<button class="${current.id===m.id?"chosen":""}" data-act="select-doc" data-id="${m.id}">
        <span>${categories[m.category]} · ${stamp(m.received_at,true)}</span><b>${m.filename}</b>${m.thread_notice?h`<small class="late">关联待核</small>`:null}</button>`)}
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
        <details><summary>核对消息与指纹</summary><p>消息标识　${current.message_id}</p>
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
