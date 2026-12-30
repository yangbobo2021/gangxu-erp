// SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
// Personal work is a fresh projection. Background checks never move focus or write a form.
import {$, api, button, h, icon, modal, stamp} from "./ui.js";

let current, timer;
const key = item => JSON.stringify([item.key, item.phase, item.path, item.owner, item.state, item.late]);
const byState = [["todo","待我处理"],["waiting","进行中"],["done","已完成"]];
export function badge(){
  return h`<button type="button" data-tasks aria-label="待办与进度" title="待办与进度">
      ${icon("stack",16)}<b>${current?.summary??"待办"}</b><span>看进度</span></button>`;
}
function list(s){
  return h`<div class="my-list">
    <p>${s.me.name} · 上海时间 ${stamp(s.at,true)}　优先看已到期和现在能办的事。</p>
    ${byState.map(([state,label])=>{
      const rows=s.items.filter(i=>i.state===state);
      return h`<section><h3>${label} <small>${rows.length}</small></h3>
        ${rows.map(i=>h`<a href="${i.path}">
          <span><b>${i.title}</b><small>${state==="done"?"对客负责人 · ":"本事项由"}${i.owner}${state==="done"?"":"负责"}${i.next_check&&state!=="done"&&Date.parse(i.next_check)>Date.parse(s.at)?" · "+stamp(i.next_check,true)+" 检查进度":""}</small></span>
          <span class="${i.late?"late":""}">${state==="done"?"查结果":i.due?stamp(i.due,true)+(i.late?" 已到期":" 前"):"查看"} ${icon("chevron",14)}</span></a>`)}
      </section>`;
    })}
    <footer>${button("回到当前页面","close")}</footer></div>`;
}
function show(s, item){
  const live=$("#arrival");
  if(!item){live.replaceChildren();return;}
  live.innerHTML=h`<a href="${item.path}">${icon("stack",16)} 新待办　${item.title} · ${item.due?stamp(item.due,true)+(item.late?" 已到期":" 前"):"查看"} ${icon("chevron",16)}</a>
    <button type="button" aria-label="稍后从待办与进度查看" data-later>${icon("close",16)}</button>`;
  s.alert=key(item);
}
async function refresh(s){
  if(!s||current!==s||s.fetching)return;
  s.fetching=api("notices");
  try{
    const reply=await s.fetching;
    if(s!==current||s.again)return;
    if(reply.actor!==s.me.id||reply.role!==s.me.role||reply.version!==s.me.authority){
      close();
      return s.fail(Object.assign(Error("当前身份已变化，请重新登录。"),{status:401}));
    }
    document.dispatchEvent(new CustomEvent("work-refreshed",{detail:reply}));
    const todo=reply.items.filter(i=>i.state==="todo");
    // The inbox can open the current letter without its id in the URL. Its own
    // in-place update already tells the typist to recheck this same item.
    const reading=$("#inbox")?.dataset.current;
    const next=todo.find(i=>!s.previous?.has(key(i))&&i.path.split("#")[0]!==location.pathname&&
      !(reading&&i.path==="/inbox/"+reading)&&
      (s.previous || !i.path.startsWith("/inbox/")&&location.pathname.startsWith("/inbox")));
    if(next)show(s,next);
    else if(s.alert&&!todo.some(i=>key(i)===s.alert))show(s,null);
    s.previous=new Set(todo.map(key));
    const waiting=reply.items.filter(i=>i.state==="waiting").length;
    s.summary=todo.length||!waiting?"待办 "+todo.length:"进行中 "+waiting;
    s.at=reply.at;s.items=reply.items;
    for(const b of document.querySelectorAll("[data-tasks] b"))b.textContent=s.summary;
    const editor=$("#sheet[open] form[data-help]");
    if(editor&&s.me.id===reply.actor&&editor.dataset.owner){
      const row=reply.items.find(t=>t.key===editor.dataset.uid);
      if(row?.principal&&String(row.principal)!==editor.dataset.owner){
        const el=$("#sheet .error");
        if(el)el.textContent="对客主责已变。请先退出这次编辑，按最新接收人重新核对。";
      }
    }
    s.error=null;
  }catch(e){
    if(s!==current)return;
    s.error=e;
    if([401,403].includes(e.status))return s.fail(e);
    for(const b of document.querySelectorAll("[data-tasks] b"))b.textContent="!";
  }finally{
    s.fetching=null;
    if(current===s){
      clearTimeout(timer);
      if(s.again){s.again=false;refresh(s);}
      else timer=setTimeout(()=>{if(document.hidden)timer=null;else refresh(s);},3400);
    }
  }
}
export function close(){
  clearTimeout(timer);current=null;
  $("#arrival").replaceChildren();
}
export function listen(me, fail){
  if(current?.me.id===me.id&&current.me.role===me.role)return;
  close();
  current={me,fail,items:[]};
  refresh(current);
}
document.addEventListener("work-changed",()=>{
  const s=current;
  if(!s)return;
  s.summary="核对中";
  for(const b of document.querySelectorAll("[data-tasks] b"))b.textContent=s.summary;
  if(s.fetching)s.again=true;
  else refresh(s);
});
document.addEventListener("visibilitychange",()=>{if(!document.hidden)refresh(current);});
document.addEventListener("click",async e=>{
  if(e.target.closest("[data-later]"))$("#arrival").replaceChildren();
  const b=e.target.closest("[data-tasks]"), s=current;
  if(!b||!s)return;
  b.disabled=true;
  try{
    await (s.fetching?.catch(()=>{})||refresh(s));
    if(s.fetching)await s.fetching.catch(()=>{});
    if(current!==s||!b.isConnected||$("#sheet").open)return;
    show(s,null);
    modal("待办与进度",s.error?h`<p>暂时无法核实最新工作，请检查网络再打开。</p>`:list(s));
  }finally{b.disabled=false;}
});
