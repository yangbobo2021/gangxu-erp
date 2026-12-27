// SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
// Only this window can acknowledge its own rendered original. Saved history never auto-plays.
import {api,h,$,icon,roles,stamp,usageText} from "./ui.js";
import * as incoming from "./intake.js";
import {cmd,mailWarning} from "./intake-view.js";

export const windowID=crypto.randomUUID();
const busy=r=>["queued","running","stopping"].includes(r.state);
const tray=()=>$("#copilot");
const nav=(label,id,key="",cls="text")=>h`<button type="button" class="${cls}" data-w="${id}" data-key="${key}">${label}</button>`;
let current,layout,resize,fail;
export const launcher=s=>s.me.skills.includes("work")&&!s.q?nav(h`${icon("spark")} 我的助理`,"open","","launch"):null;

export function bind(state,resizeTray,onFail){
  layout=state;resize=resizeTray;fail=onFail;
}
export const open=()=>Boolean(current);
export function close(){
  if(!current)return;
  clearTimeout(current.timer);
  current=null;
  document.body.classList.remove("assisting");
  tray().replaceChildren();
  tray().hidden=true;
}
function duties(d){
  if(!d.rows)return h`<p>正在核对在办事项…</p>`;
  const m=d.me.mandate;
  const grant=m&&d.inbox?h`<div class="grant">
    <b>本人读信委托 · ${m.active?"至 "+stamp(m.until,true):"未生效"}</b>
    <p>须有企业许可与原件授权。只提取待核内容。</p>
    ${cmd("delegate",m.active?"调整期限":"限时委托","","in-small")}
    ${m.active?cmd("delegate","撤销委托","revoke","in-small"):null}</div>`:null;
  return h`<div class="between"><h3>在办 · ${d.rows.length} 项</h3>${nav("重新核对","refresh")}</div>
    ${d.inbox?h`<div data-mail-warning>${mailWarning(d.inbox.coverage)}</div>`:null}
    ${d.rows.map(r=>{
      const path=r.kind==="draft_review"?"/decisions/"+r.inquiry:r.kind==="demand"?"/inbox/"+r.id:r.inquiry?"/inquiries/"+r.inquiry+(r.kind==="help"?"#compare":""):"/inbox/";
      return h`<section class="duty-item">
        <a href="${path}">${r.reference} ${r.purpose} ${icon("chevron",14)}</a>
        <p>${r.owner} 负责${r.pending?" · "+r.pending+" 待接":""} ${r.state==="exception"?"· 需主管安排":""}</p>
        ${r.follow_at?h`<p class="${r.follow_due?"late":""}"><b>${r.follow_due?"现在跟进 · 原定":"需跟进"} ${stamp(r.follow_at,true)}</b></p>`:null}
        <small class="${r.late?"late":""}">${r.late?"已超时 · ":""}${r.kind==="help"?"核价交回":r.kind==="draft_review"?"选稿交回":r.kind==="demand"&&r.purpose==="来件待核"?"回复客户":"期限"} ${stamp(r.due_at,true)}</small>
        <small>系统检查进度 · ${r.last_check?"上次 "+stamp(r.last_check,true)+" · ":""}下次 ${stamp(r.next_check,true)}，不代人联系</small>
      </section>`;
    })}
    ${!d.rows.length?h`<p>目前没有分到你的在办事项。请另核对邮箱有没有新信。</p>`:null}
    ${grant}
    ${d.readings.length?h`<details class="reading-log" ${d.readings.some(busy)?"open":""}>
      <summary>查看邮件读取记录 · ${d.readings.length} 份</summary>
      <small>这里只记录系统如何读信。当前还需处理的事项列在上方。</small>
      ${d.readings.map(r=>h`<section class="trail-section">
        <a href="/inbox/${r.subject}">${r.reference||"待核来件"}</a><p>${r.detail}</p>
        ${usage(r.invocation)}
        ${busy(r)&&r.state!=="stopping"?cmd("takeover","接管读信",r.id+"/"+r.version,"in-small"):null}
      </section>`)}
    </details>`:null}`;
}
function usage(u){
  return u?.model?h`<small>${u.model==="fixture"?"受控替身":u.model} · ${usageText(u)}</small>`:null;
}
function grouped(cards){
  const map=new Map();
  for(const c of cards){
    const key=JSON.stringify(c.lines);
    if(!map.has(key))map.set(key,{...c,parts:new Set()});
    map.get(key).parts.add(c.part);
  }
  return [...map.values()].map(c=>({...c,part:[...c.parts].join(" ")}));
}
function turn(r){
  const result=r.result;
  return h`<article class="turn" data-job="${r.id}" data-state="${r.state}">
    ${r.question?h`<div class="question">${r.question}</div>`:null}
    <small>${stamp(r.created,true)} · ${r.id.slice(0,8)} </small>${usage(r.invocation)}
    <p class="stage" role="status">${r.detail}</p>
    ${busy(r)&&r.state!=="stopping"?nav("停止，改由我处理","stop",r.id):null}
    ${r.inquiry?h`<a href="/inquiries/${r.inquiry}">回到询价</a>`:null}
    ${result?h`<div class="cards">
      ${grouped(result.cards).map(c=>h`<section data-kind="${c.kind}"><b>${c.part}</b>${c.lines.map(l=>h`<p>${l}</p>`)}</section>`)}
      ${result.gaps.map(t=>h`<p class="late">待核 · ${t}</p>`)}
      ${result.view?h`<small class="view-result">${r.landing?"已核对页面 · "+stamp(r.landing.at,true):"此窗口尚未定位，保留当前输入"}</small>
        <a href="/inbox/${result.view.id}">查看来件</a>`:null}
      <small>${result.day} · 共核对 ${result.total} 项 · 未办理业务</small>
    </div>`:null}
  </article>`;
}
function paint(d){
  if(current!==d)return;
  const slot=$("#work-results");
  const top=slot.scrollTop, wasOpen=$(".reading-log",slot)?.open;
  slot.innerHTML=d.tab==="todo"?duties(d):h`${d.records.length?d.records.map(turn):h`<p>还没有本人的协作记录。</p>`}`;
  if(wasOpen&&$(".reading-log",slot))$(".reading-log",slot).open=true;
  slot.scrollTop=top;
  for(const b of tray().querySelectorAll('[data-w="tab"]'))b.setAttribute("aria-pressed",String(b.dataset.key===d.tab));
}

function scope(){
  const box=incoming.current();
  const target=box?.item;
  const rows=box?box.records:layout.rows;
  const ids=box?[...document.querySelectorAll("#in-list .in-ticket")].map(b=>b.dataset.key):[...document.querySelectorAll("#work .record")].map(b=>b.dataset.id);
  return {box,target,rows:rows.filter(r=>ids.includes(r.id)),ids};
}
function options(){
  const {box,target,rows}=scope();
  const one=target&&rows.some(x=>x.id===target.id);
  return h`<div class="work-scope">
    <select name="range" aria-label="核对范围">
      <option value="overview">全部本人待办</option>
      ${one?h`<option value="current" ${location.pathname.endsWith(target.id)?"selected":""}>本件 · ${target.reference||target.subject}</option>`:null}
      ${rows.length?h`<option value="selected">勾选${box?"来件":"询价"}</option>`:null}
    </select>
    <select name="filter" aria-label="待办筛选"><option value="all">不限</option>
      <option value="mine">我负责</option><option value="pending">待我接手</option><option value="late">已超时</option>
    </select></div>
    <div class="work-multi" hidden>${rows.map(r=>h`<label class="in-check"><input type="checkbox" name="chosen" value="${r.id}" data-version="${r.version}">${r.reference||r.subject} · ${r.owner}</label>`)}</div>`;
}
function syncFields(){
  const f=$("#work-ask");
  if(!f)return;
  const choice=f.elements.range.value;
  $(".work-multi",f).hidden=choice!=="selected";
  f.elements.filter.hidden=choice!=="overview";
  f.elements.range.dataset.target=choice==="current"?incoming.current()?.item?.id:"";
}
function shell(d){
  const me=d.me;
  layout.assisting=false;
  tray().hidden=false;
  document.body.classList.add("assisting");
  tray().innerHTML=h`<div class="grip" role="separator" tabindex="0" aria-label="调节助理宽度" aria-orientation="vertical"></div>
    <header class="between"><h2>${icon("spark")} 我的助理</h2>
      <button data-w="close" type="button" aria-label="收起助理" class="icon-button">${icon("close")}</button></header>
    <div class="context-line between"><span>${me.name} · ${roles[me.role]}</span>
      <div>${nav("待办","tab","todo")}${nav("进度与回答","tab","log")}</div></div>
    ${layout.q&&!d.inbox?h`<button type="button" class="text" data-act="assistant">返回本票 · ${layout.q.reference}</button>`:null}
    <div class="conversation" id="work-results"></div>
    ${me.skills.includes("work")?h`<form id="work-ask">
      <div class="range-options">${options(d)}</div>
      <textarea name="question" aria-label="交代工作" maxlength="240" required rows="2" placeholder="告诉我谁在跟进，还缺什么…"></textarea>
      <div class="between"><small>虚构材料 · 只读核对</small><button class="primary">提问 ${icon("chevron",14)}</button></div>
    </form>`:null}`;
  resize(tray());syncFields();paint(d);
}
async function refresh(d){
  const mark=d.sent.size;
  const [tasks,log]=await Promise.all([api("query",{topic:"work"}),api("activity")]);
  if(d!==current)return;
  d.rows=tasks.rows;d.readings=log.readings;
  if(d.sent.size===mark){
    const pending=d.records.filter(r=>busy(r)&&d.sent.has(r.id));
    d.records=[...pending,...log.records.filter(r=>!pending.some(old=>old.id===r.id))];
  }
  paint(d);watch(d);
}
function watch(d){
  if(d!==current)return;
  clearTimeout(d.timer);
  if(d.records.some(busy)||d.readings.some(busy)){
    d.timer=setTimeout(()=>poll(d).catch(e=>{if(current===d)fail(e);}),850);
  }
}
async function poll(d){
  if(d!==current)return;
  await Promise.all(d.records.filter(busy).map(async r=>{
    const p=await api("progress",{id:r.id});
    if(d!==current||!busy(r))return;
    Object.assign(r,p);
    if(p.state==="stale"){delete r.question;delete r.inquiry;}
    if(p.intent!=="work"){delete r.result;return;}
    const v=p.result?.view;
    if(v&&!r.landing&&p.scope.window===windowID&&d.sent.has(r.id)&&
      d.sent.get(r.id)===signature()&&Date.now()<Date.parse(p.finished)+900000){
      const observed=incoming.locateOriginal(v);
      if(observed)r.landing=await api("arrive",{id:r.id,window:windowID,observed});
    }
  }));
  if(d!==current)return;
  if(d.readings.some(busy))d.readings=(await api("activity")).readings;
  if(current===d){paint(d);watch(d);}
}
const signature=()=>{
  const box=incoming.current();
  return JSON.stringify([box?.item?.id,box?.item?.version,box?.edits,box?.filter,box?.term,box?.letter,box?.mode]);
};
export async function ask(f){
  const d=current,{box,target,rows}=scope();
  const choice=f.elements.range.value,question=f.elements.question.value.trim();
  if(!choice)throw Error("请重选核对范围。");
  const overview=choice==="overview";
  const activeFilter=box?box.filter:layout.scope;
  const filter=overview?f.elements.filter.value:["mine","pending","late"].includes(activeFilter)?activeFilter:"all";
  const picks=choice==="current"?[target]:[...f.querySelectorAll("input:checked")].map(x=>({id:x.value,version:Number(x.dataset.version)}));
  if(choice==="current"&&target?.id!==f.elements.range.dataset.target)throw Error("当前来件已变化，请重新选择。");
  if(!overview&&(!picks.length||picks.some(t=>!t||!rows.some(r=>r.id===t.id&&r.version===t.version))))throw Error("请按当前可见范围重新勾选。");
  const targets=overview?[]:picks.map(({id,version})=>({id,version}));
  const where=signature();
  const r=await api("assist",{intent:"work",key:crypto.randomUUID(),question,filter,
    window:windowID,editor:String(box?.edits||0),scope:overview?"overview":box?"demand":"inquiries",targets});
  if(!d||current!==d)return;
  d.sent.set(r.id,where);
  if(!d.records.some(x=>x.id===r.id))d.records.unshift({...r,question,created:d.me.at});
  if(f.elements.question.value.trim()===question)f.elements.question.value="";
  d.tab="log";paint(d);$("#work-results").scrollTop=0;watch(d);
}

document.addEventListener("click",async e=>{
  const b=e.target.closest("button[data-w]");
  if(!b||b.disabled)return;
  b.disabled=true;
  try{
    const action=b.dataset.w,k=b.dataset.key;
    if(action==="open"){
      if(current){close();return;}
      const inbox=incoming.current();
      current={me:inbox?.me||layout.me,inbox,tab:"todo",records:[],readings:[],sent:new Map()};
      shell(current);await refresh(current);
    }else if(action==="close")close();
    else if(current){
      const d=current;
      if(action==="tab"){d.tab=k;paint(d);$("#work-results").scrollTop=0;}
      if(action==="refresh")await refresh(d);
      if(action==="stop"){
        await api("stop",{id:k});await refresh(d);
      }
    }
  }catch(err){fail(err);}
  finally{b.disabled=false;}
});
document.addEventListener("change",e=>{if(e.target.closest("#work-ask"))syncFields();});
document.addEventListener("inbox-updated",()=>{
  const d=current;
  if(!d)return;
  const c=incoming.current();
  if(!c||c.me.id!==d.me.id||c.me.role!==d.me.role){close();return;}
  d.me=c.me;
  const area=$(".range-options",tray());
  if(area){
    const f=$("#work-ask");
    const {range,filter,question}=f.elements;
    // A refreshed ticket must never reinterpret typed words against another selection.
    if(question.value.trim()||area.querySelector("input:checked")){
      if(range.value==="current"&&range.dataset.target!==c.item?.id)range.selectedIndex=-1;
    }else{
      const old=filter.value;
      area.innerHTML=options();f.elements.filter.value=old;syncFields();
    }
  }
  refresh(d).catch(fail);
});
