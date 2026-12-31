// SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
// Persist the editable surface separately from the inquiry and its signed action previews.
import {api,h,$,button,icon,notify,stamp,usageText} from "./ui.js";
import {standard,shown} from "./comparison.js";
import {editor} from "./pricing.js";
import {busy} from "./extract.js";
import {windowID,close as closeWork,open as workOpen} from "./work.js";

const names={summary:"询价",compare:"比选",history:"责任履历",sources:"原件",drafts:"草稿"};
export function launcher(s){
  return s.q?button(s.me.prepare?.person?"查原件与视图":"询价助手","assistant","launch","","spark"):null;
}
function groupedCards(cards){
  const groups=new Map();
  for(const card of cards){
    const key=JSON.stringify([card.kind,card.tab,card.origin,card.lines]);
    if(!groups.has(key))groups.set(key,{...card,parts:[]});
    groups.get(key).parts.push(card.part);
  }
  return [...groups.values()];
}
function receipt(run){
  const inv=run.invocation;
  const errors=run.result?.unanswered||[];
  const refs=run.result?.references||[];
  return h`<article class="turn" data-state="${run.state}" data-id="${run.id}">
    <div class="question">${run.question}</div>
    <small>${inv?inv.model==="fixture"?"受控替身":inv.model:"任务"} · ${run.id.slice(0,8)}
      ${inv?" · "+usageText(inv):null}</small>
    <p role="status" class="stage">${busy(run)?icon("sync",15):icon("spark",15)}
      ${run.detail}</p>
    ${run.result?h`<div class="cards">
      ${groupedCards(run.result.cards).map(card=>h`<section>
        <div class="between"><b>${card.parts.join("　")}</b>
        ${card.draft?button("看草稿","see-draft","text",card.draft.id):card.tab?button("看"+names[card.tab],card.origin?"source-go":"jump","text",card.origin||card.tab):null}</div>
        ${card.lines.map(line=>h`<p>${line}</p>`)}
      </section>`)}
      ${refs.length?h`<section class="proof-links"><b>核对比选依据</b>
        ${refs.map(ref=>h`<div class="between">
          ${button(ref.label,"source-go","text",ref.origin,"file")}
          <small>${ref.filename}</small></div>`)}
      </section>`:null}
      ${errors.map(t=>h`<p class="late">还待核对 · ${t}</p>`)}
      </div>
      <small class="view-result">${run.landing?"页面已核对 · "+names[run.landing.tab]:"尚未确认页面落点"}</small>
      <small>${run.result.business}</small>`:null}
    </article>`;
}
export function tray(s){
  if(workOpen())return;
  const root=$("#copilot");
  const shown=s.assisting&&s.q;
  document.body.classList.toggle("assisting",!!shown);
  if(!shown){root.hidden=true;root.replaceChildren();return;}
  const list=s.desk.records;
  const latest=list.at(-1);
  root.hidden=false;
  root.innerHTML=h`<div class="grip" role="separator" tabindex="0" aria-label="调节助手宽度" aria-orientation="vertical"></div>
    <header class="between"><h2>${icon("spark")} 询价助手</h2>
    ${s.me.skills.includes("work")?h`<button type="button" data-w="open" class="text">我的待办</button>`:null}
    <button aria-label="收起助手" type="button" class="icon-button" data-act="collapse">${icon("close")}</button></header>
    <div class="context-line between"><span>${s.q.reference} · v${s.q.version}　${s.me.name}</span>
     ${s.desk.view||latest?.state==="ready"||busy(latest)?button("接续任务","resume","text"):null}</div>
    <div class="conversation">
    ${s.desk.stale?h`<p class="hint caution">原依据已有变化，已隔离旧预填。请核对后重新提问。</p>`:null}
    ${list.length?list.map(receipt):h`<section class="welcome">
      <div>${icon("spark",26)}</div><h2>一起核对这份询价</h2>
      <p>从主责人、承诺时间到供应商回价，都可以回到当前业务查证。</p>
      <p>只查看与预填。你可以随时手动接手。</p></section>`}
    </div>
    <form id="ask">
      ${s.syncNote?h`<small class="sync-state">${s.syncNote}</small>`:null}
      <textarea name="question" aria-label="交代工作" maxlength="240" required rows="2" placeholder="例如，比较两家回价，谁负责跟进？">${s.unsent||""}</textarea>
      <div class="between"><small>虚构演练 · 无外发</small>
      <button class="primary" ${busy(latest)?"disabled":""}>提问 ${icon("chevron",16)}</button></div>
    </form>`;
  const box=$(".conversation",root);
  box.scrollTop=box.scrollHeight;
  resizeTray(root);
}
export function resizeTray(root){
  const grip=$(".grip",root);
  const resize=w=>document.body.style.setProperty("--desk-size",Math.max(320,Math.min(520,w,innerWidth*.39))+"px");
  grip.onpointerdown=e=>grip.setPointerCapture(e.pointerId);
  grip.onpointermove=e=>{if(grip.hasPointerCapture(e.pointerId))resize(innerWidth-e.clientX);};
  grip.onkeydown=e=>{if(["ArrowLeft","ArrowRight"].includes(e.key))resize(root.offsetWidth+(e.key==="ArrowLeft"?24:-24));};
}

export function writing(s){
  if(!s.working)return null;
  const rate=s.rates.find(r=>r.link===s.working.link);
  if(!rate?.checked)return null;
  return h`<details class="writing panel space" ${s.tab==="compare"?"open":""}>
    <summary>${icon("file")} 预填 · ${rate.code}　<span class="sync-state">${s.syncNote||"仅供核对"}</span></summary>
    ${editor(s,rate.link,true)}
  </details>`;
}

function readForm(){
  const f=$(".writing form");
  return f?{link:f.dataset.link,...Object.fromEntries(new FormData(f))}:null;
}
function view(s){
  const layout=s.compare?.temporary?(({scope,panels,sort,columns,only,members})=>({scope,panels,sort,columns,only,members}))(s.compare):null;
  const draft=s.tab==="drafts"&&(s.drafts.find(d=>d.id===s.draft)||s.drafts[0]);
  const fragment=s.pendingSource?.id===s.selectedDoc?s.pendingSource?.fragment:undefined;
  return {tab:s.tab,layout,link:s.rate||null,marked:s.marked||[],origin:s.selectedDoc||null,fragment,
          draft:draft?{id:draft.id,sequence:draft.sequence,version:draft.version}:undefined,
          working:readForm()||s.working||null};
}
function inspect(s,proposed){
  const root=$("#work");
  const tab=$(".tabs .active")?.dataset.id;
  if(root.dataset.inquiry!==s.q.id||root.dataset.version!==String(s.q.version)||tab!==proposed.tab)
    throw Error("页面对象发生变化，未回报成功。");
  const observed={tab,layout:null,link:null,marked:[],origin:null,working:readForm()};
  if(tab==="sources"){
    const article=$(".original",root);
    observed.origin=article?.dataset.origin||null;
    if(proposed.fragment){
      const node=$("pre[data-section=body]",article), mark=$("mark",node);
      if(!mark?.getClientRects().length||node.textContent!==s.pendingSource.body||
         mark.textContent!==s.pendingSource.quote)throw Error("补件原文或高亮未正确显示。");
      const start=[...node.textContent.split(mark.textContent)[0]].length;
      observed.fragment={sha:article.dataset.sha,start,end:start+[...mark.textContent].length};
    }
  }
  if(tab==="drafts"&&proposed.draft){
    const selected=$(".draft-row[aria-pressed=true]",root), detail=$("aside[data-draft]",root);
    if(!detail?.getClientRects().length||selected?.dataset.id!==detail.dataset.draft)
      throw Error("选中的草稿与明细不符，未回报成功。");
    observed.draft={id:detail.dataset.draft,sequence:Number(detail.dataset.sequence),version:Number(detail.dataset.version)};
  }
  if(tab==="compare"){
    const picked=$(".offer[aria-pressed=true]");
    observed.link=picked?.dataset.id||null;
    const panels=[...root.querySelectorAll("[data-panel]")];
    const offers=$(".compare");
    if(offers){
      for(const p of panels.slice(1)){
        if(p.dataset.code!==picked?.dataset.code)throw Error("联动依据不正确。");
      }
      const marked=new Set([...root.querySelectorAll("[data-marked=yes]")].map(n=>n.dataset.id));
      if(marked.size!==proposed.marked.length||!proposed.marked.every(k=>marked.has(k)))
        throw Error("选中方案不一致。");
      observed.marked=proposed.marked;
      const layout={columns:[...offers.querySelectorAll(".offer.head [data-key]")].map(el=>el.dataset.key),
        panels:panels.map(n=>n.dataset.panel),sort:$(".filters .active",offers).dataset.id,scope:offers.dataset.scope};
      const codes=[...offers.querySelectorAll(".offer[data-code]")].map(el=>el.dataset.code);
      const expected=shown(s,proposed.layout).map(row=>row.code);
      if(codes.length!==expected.length||codes.some((k,i)=>k!==expected[i]))
        throw Error("实际行或顺序与比选要求不一致。");
      if(proposed.layout.only)layout.only=codes[0];
      if(proposed.layout.members?.length)layout.members=codes;
      observed.layout=layout;

    }else if(s.rates.length||!$(".procurement-empty"))throw Error("比选表未能展示。");
  }
  return observed;
}
function setView(s,v){
  s.compare=v?.layout?{...v.layout,title:"临时比选",temporary:true}:{...standard};
  s.marked=v?.marked||[];
  s.rate=v?.link;
  s.selectedDoc=v?.origin;
  s.draft=v?.draft?.id;
  s.working=v?.working;
}
export function openDesk(s,newObject,basisChanged){
  if(newObject){
    setView(s,s.desk?.view);
    s.viewChanged=false;s.dirty=false;s.unsent="";s.syncNote="";
  }else if(s.desk?.stale&&basisChanged){
    setView(s,null);s.dirty=false;s.syncNote="依据已变化";
  }
}
export function handlers(s,render,go,fail,snapshot){
  let runNumber=0;
  function applied(v){
    setView(s,v);
    s.viewChanged=false;s.dirty=false;s.tab=v.tab;
    history.pushState({},"","/inquiries/"+s.q.id+"#"+s.tab);
    render();
    const exact=v.fragment?$(".original mark"):v.draft?$("aside[data-draft]"):null;
    if(exact)exact.scrollIntoView({block:"center"});
    else if(innerWidth<=980&&s.assisting){
      const focus=$(".writing[open]")||$(".offer[aria-pressed=true]")||$(".original")||$(".tabs");
      focus?.scrollIntoView({block:"start"});
    }else window.scrollTo(0,0);
  }
  function synced(result){
    // Only this page's own acknowledgement advances the inline prefill, never a parked dialog.
    Object.assign(s.desk,result,{stale:false});
    const form=$(".writing form");
    if(form)form.dataset.revision=result.revision;
  }
  async function save(clear=false){
    const candidate=view(s);
    if(clear)candidate.working=null;
    const {q,desk}=s;
    const result=await api("sync",{inquiry:q.id,basis:desk.basis,revision:desk.revision,view:candidate});
    if(s.q?.id!==q.id||s.desk!==desk)return;
    synced(result);
    s.working=result.view.working;
    s.viewChanged=false;s.dirty=false;
    s.syncNote=clear?"已清空预填":"已同步 · 第 "+result.revision+" 次";
    if(clear)render();
    else {tray(s);document.querySelectorAll(".sync-state").forEach(t=>t.textContent=s.syncNote);}
  }
  async function land(r){
    if(document.hidden||r.scope.window&&r.scope.window!==windowID||Date.now()>=Date.parse(r.finished)+900000||s.dirty||s.viewChanged||$("#sheet").open||s.q.id!==r.scope.inquiry||s.desk.revision!==r.scope.revision||s.desk.basis!==r.scope.basis){
      notify("手动接管或依据已变化，页面未被替换。");return;
    }
    const before=view(s),epoch=s.desk;
    try{
      const proposal=r.result.view;
      applied(proposal);
      const observed=inspect(s,proposal);
      const ack=await api("land",{id:r.id,observed,window:windowID});
      if(epoch!==s.desk)return;
      synced({revision:ack.revision,view:proposal});
      r.landing=ack;
      tray(s);
    }catch(e){
      if(s.desk===epoch&&!s.dirty)applied(before);
      fail(e);
    }
  }
  async function wait(run){
    const mark=++runNumber, desk=s.desk;
    const record=desk.records.find(r=>r.id===run.id);
    while(mark===runNumber&&s.desk===desk){
      Object.assign(record,run);tray(s);
      if(!busy(run)){
        if(run.state==="ready"&&!run.landing&&s.assisting)await land(record);
        return;
      }
      await new Promise(done=>setTimeout(done,500));
      if(mark!==runNumber||s.desk!==desk)return;
      run=await api("progress",{id:run.id});
    }
  }
  return {
    assistant:()=>{closeWork();s.assisting=true;tray(s);},collapse:()=>{s.assisting=false;tray(s);},
    jump:t=>go(s.q.id,t),
    ask:async f=>{
      const text=f.elements.question.value.trim();
      if(!text||busy(s.desk.records.at(-1)))return;
      if(s.dirty||s.viewChanged)await save();
      const desk=s.desk;
      const job=await snapshot(()=>api("assist",{intent:"plan",inquiry:s.q.id,question:text,
        key:crypto.randomUUID(),window:windowID,revision:desk.revision,basis:desk.basis,tab:s.tab}));
      if(!job||desk!==s.desk)return;
      s.unsent="";
      desk.records.push({...job,question:text});
      await wait(job);
    },
    resume:async()=>{
      if(s.dirty)throw Error("请先同步手改。");
      const uid=s.q.id;
      const desk=await snapshot(()=>api("workspace",{inquiry:uid}));
      if(!desk||uid!==s.q?.id)return;
      if(s.desk.basis!==desk.basis){await go(uid);notify("业务数据变化，请重新核对。");return;}
      s.desk=desk;
      const last=desk.records.at(-1);
      if(busy(last)||last?.state==="ready"&&!last.landing){
        const first=await snapshot(()=>api("progress",{id:last.id}));
        if(first&&s.desk===desk)await wait(first);
      }else if(desk.view){s.syncNote="已同步 · 第 "+desk.revision+" 次";applied(desk.view);}
      else tray(s);
    },
    sync:()=>save(),discard:()=>save(true),
    standard:()=>{s.marked=[];s.compare={...standard};render();}
  };
}
