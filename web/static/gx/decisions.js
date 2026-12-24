// SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
// The board presents one decision at a time. Only typed actions can change a business record.
import {h,$,api,avatar,brand,field,icon,modal,notify,roles,stamp} from "./ui.js";

const action=(label,key,cls="",id="",symbol="")=>h`<button type="button" class="${cls}" data-choice="${key}" data-value="${id}">${symbol?icon(symbol,16):null}${label}</button>`;
const usd=x=>x==null?"—":Number(x).toLocaleString("en-US",{minimumFractionDigits:2,maximumFractionDigits:2});
const stateText={price:"待定价",hold:"待复核",priced:"内部稿已存",returned:"核价已交回"};
const delta=v=>Number(v)===0?"持平":(Number(v)>0?"增加 ":"减少 ")+usd(Math.abs(Number(v)));
const day=value=>stamp(value,true);
let app,epoch=0,timer;

export function stop(){
  clearTimeout(timer);
  if(app){
    clearTimeout(app.debounce);
    app.events.abort();
    app=null;
  }
  ++epoch;
}

function heading(s){
  const m=s.me,d=s.item;
  return h`<div class="decision-top"><div>${brand()}<a class="on" href="/decisions/">我的工作</a>
    <a href="/inquiries/">客户询价</a>
    <span class="env-note">本机演练 · 无业务外发</span>
    <span class="profile">${avatar(m.name)}<b>${m.name}</b><span>${roles[m.role]}</span>
      <button type="button" class="icon-button" data-act="logout" aria-label="退出登录" title="退出登录">${icon("exit")}</button>
    </span></div></div>
  <div class="decision-bread"><div>${icon("stack",16)} 我的工作 ${d?h`${icon("chevron",14)}<b>${d.reference}</b>`:null}</div>
    <div>${s.at?h`<span>上海　${day(s.at)}</span>`:null}${action("刷新","refresh","text","","sync")}</div>
  </div>`;
}

function summary(d){
  const good=d.options.filter(o=>o.verified);
  const before=good.find(o=>o.previous)?.previous;
  return h`<div class="decision-summary"><div class="decision-route">
    <span>${icon("plane",17)} ${d.route.replace("-"," → ")}</span>
    <b>${d.customer}</b> · ${d.reference} · ${d.service}</div>
    <div class="decision-quantity">${before&&+before.gross_kg!==+d.gross_kg?h`<del>${+before.gross_kg} kg</del> → `:null}<strong>${+d.gross_kg} kg</strong>
    ${action("改重原文","origin","text","","file")}</div></div>`;
}

function receipt(s){
  const d=s.item,good=d.options.filter(o=>o.verified);
  return h`<aside class="decision-status">
    <h3>办理进度</h3>
    <div class="status-steps">
      <section class="ok"><b>客户要求已核对</b><p>${s.q.cargo} · ${s.q.boxes} 箱 · ${+s.q.volume_cbm} m³</p>
      <p>${d.preference} · ${d.owner} 对客</p></section>
      <section class="ok"><b>${d.checker} 已交回核价</b>
      <p>${day(d.checked_at)}　${good.length} 份当前有效</p>
      ${action("查看核价回执","evidence","text","","file")}</section>
      <section><b>${stateText[d.state]}</b><p>${d.seller?"由你跟进":"销售 · "+d.owner}</p></section>
    </div>
    <div class="decision-due">${icon("time",17)} <b>${d.replied_at?"客户回复已登记":"尚未回复客户"}</b>
      <p>${d.due_at?day(d.due_at)+" 前"+(d.replied_at?"履行承诺":"首次回复"):"暂无待处理回复"} · 上海</p></div>
    <a class="standard-link" href="/inquiries/${d.inquiry}#compare">打开询价详情 ${icon("chevron",16)}</a>
  </aside>`;
}

function tile(s,o){
  const draft=o.current||o.previous,trial=o.trial;
  return h`<article class="choice-tile">
    <div class="between"><span class="option-title"><strong>${o.label}</strong> ${o.supplier} <small>${o.code}</small></span>
     <b>预计 ${o.days} 天</b></div>
    <div class="cost-line"><div><small>采购成本 · USD</small><strong>${usd(o.cost)}</strong></div>
      <span class="routing">${o.transfer}</span></div>
    <div class="test-line"><span>${o.current?"本稿售价":"沿用旧售价"}<b>${usd(draft?.sale)}</b></span>
      <span>预计毛利<b>${usd(trial?.profit)}</b></span></div>
    <p>${o.previous?h`上版毛利 ${usd(o.previous.profit)} · ${delta(trial.vs_prior)}`:"尚无历史售价"}</p>
    <div class="decision-row">${action("依据","basis","text",o.link,"file")}
      ${action("调整 "+o.code+" 售价","edit","choose-price",o.link,"chevron")}</div></article>`;
}

function blocked(d){
  const left=d.options.filter(o=>!o.verified);
  return left.length?h`<details class="omitted"><summary>另有 ${left.length} 份未纳入本次试算 · ${left.map(o=>o.code).join("、")}</summary>
    ${left.map(o=>h`<div><b>${o.code} · ${o.supplier}</b>
      <p>${o.issues.join("，")||"缺少本轮有效核价回执"}</p>${action("查看回价","basis","text",o.link)}</div>`)}</details>`:null;
}

function offers(s){
  const d=s.item,good=d.options.filter(o=>o.verified);
  return h`<div class="decision-lead">
    <div class="decision-kicker">${icon("check",16)} ${d.checker} 已交回 · ${good.length} 份有效核价</div>
    <h1>${good.length?"确定内部售价":"核价依据需要更新"}</h1>
    <p>${good.length?"选择一份方案调整售价。保存后由你决定是否交给同事。":"当前没有与本票条件一致的交回结果，请先复核最新依据。"}</p>
  </div>
  ${s.editor?editor(s):h`<div class="choice-grid">${good.map(o=>tile(s,o))}</div>`}
  ${good.length?h`<div class="decision-note">${icon("plane",18)}<span><b>${d.preference}</b>　${good.every(o=>["缺直飞证明","需要中转"].includes(o.transfer))?"现有方案均无法保证直飞。预计运输天数不能证明直达。":"请按各方案的航线依据核对，舱位和班期尚未确认。"}</span></div>`:null}
  ${blocked(d)}`;
}

function estimate(t){
  if(!t)return h`<small>填写有效售价可试算预计毛利。</small>`;
  return h`<div><span>预计毛利 · USD</span><strong>${usd(t.profit)}</strong></div>
    ${t.vs_prior!==null?h`<div><span>较改价前试算</span><b>${delta(t.vs_sale)}</b></div>
    <div><span>较上一版毛利</span><b>${delta(t.vs_prior)}</b></div>`:null}`;
}

function editor(s){
  const w=s.editor,o=s.item.options.find(x=>x.link===w.link);
  return h`<section class="price-editor">
    <div class="between"><span class="option-title"><strong>${o.label}</strong> ${o.supplier} <small>${o.code}</small></span>
       ${action("核价依据","basis","text",o.link,"file")}</div>
    <p>成本 USD ${usd(o.cost)} · 预计 ${o.days} 天 · ${o.transfer}</p>
    <form id="price-form">
      <div class="price-fields">${field("内部售价（USD）","sale",w.sale,"number",h`inputmode="decimal" step=".01" min=".01" max="9999999999.99"`)}
        ${field("内部有效截止 · 上海","valid_before",w.valid_before,"datetime-local",h`max="${o.valid_before.slice(0,16)}"`)}</div>
      <div data-estimate aria-live="polite">${estimate(s.trial)}</div>
      ${field("保存理由","reason",w.reason,"text",h`maxlength="240"`)}
      <p data-synced aria-live="polite">${s.syncText}</p>
      <div class="decision-row">${action("放弃本次修改","discard","text")}
        <button class="primary" type="submit">预览保存 ${icon("chevron",16)}</button></div>
    </form></section>`;
}

function saved(s){
  const current=s.item.options.filter(o=>o.current);
  return h`<div class="decision-lead"><div class="decision-kicker">${icon("check",16)} <span>已保存，尚未送选</span></div>
      <h1>核对内部稿</h1><p>目前只保存了内部版本，没有交办或对外发送。</p></div>
    ${current.map(o=>draftSummary(o,o.current))}${action("继续调整","compare","", "","back")}`;
}

function draftSummary(o,d){
  return h`<section class="price-editor summary-draft">
    <div class="between"><span class="option-title"><strong>${o.label}</strong> ${o.code} · 第 ${d.sequence} 版</span>
    ${action("核价依据","basis","text",o.link,"file")}</div>
    <p>${o.supplier} · 预计 ${o.days} 天 · ${o.transfer}</p>
    <div data-estimate><div><span>售价 · USD</span><strong>${usd(d.sale)}</strong></div>
    <div><span>采购成本</span><b>${usd(d.cost)}</b></div><div><span>预计毛利</span><b>${usd(d.profit)}</b></div></div>
    <small>有效至 ${day(d.valid_before)} · 上海　/　尚未确认舱位</small></section>`;
}

function body(s){
  if(!s.item.seller)return h`<div class="decision-lead"><div class="decision-kicker">${icon("check")} 已交回</div>
    <h1>核价已交回${s.item.owner}</h1><p>当前无需你处理。新的送选邀请会在这里显示。</p>${action("核对已交回内容","evidence")}</div>`;
  return s.item.state==="priced"&&!s.editor&&!s.comparing?saved(s):offers(s);
}

function render(s){
  const d=s.item;
  document.title=(d?d.reference+" · ":"")+"我的工作 · 港序";
  $("#app").innerHTML=h`<div class="decision-shell">${heading(s)}
    <main class="decision-work">
    ${s.items.length>1?h`<nav class="decision-nav">${s.items.map(x=>h`<a href="/decisions/${x.inquiry}">${x.reference} · ${stateText[x.state]}</a>`)}</nav>`:null}
    ${d?h`${summary(d)}
      <div class="decision-layout"><div class="decision-main">${body(s)}<div class="error" role="alert"></div></div>
      ${receipt(s)}</div>`:h`<section class="panel empty"><h2>暂无需要处理的定价事项</h2><a href="/inquiries/">查看客户询价</a></section>`}
    </main></div>`;
}

function original(s,id){
  const doc=s.docs.find(x=>x.id===id);
  if(!doc)return h`<p>当前无权查看或没有匹配原件，请重新核实。</p>`;
  return h`<div class="decision-original"><b>${doc.subject}</b><small>${day(doc.received_at)} · ${doc.sender}</small>
    <pre>${doc.body}</pre><a download href="/api/original/${doc.id}/0">下载邮件原件</a></div>`;
}

function originalDialog(s,id){modal("当时核价依据",original(s,id));}

function basis(s,o){
  modal(o.code+" · 核价依据",h`<div class="decision-proof">
    <h3>${o.supplier}　${o.transfer}</h3>
    ${o.verified?h`<p>每公斤 USD ${o.per_kg} × ${o.chargeable} kg + 安检 USD ${o.security}</p>
    <strong>合计 USD ${o.cost}</strong>　${s.item.checker} 已核
    <small>核价回执 ${o.receipt}</small>`:h`<p>${o.issues.join("，")||"本轮尚未核实"}</p>`}
    ${o.previous?h`<p>上一版基于 ${+o.previous.gross_kg} kg，采购成本 ${o.previous.cost}，售价 ${o.previous.sale}，预计毛利 ${o.previous.profit} 美元。</p>`:null}
    ${original(s,o.link)}</div>`);
}

function previewContent(s,impact){
  const o=s.item.options.find(x=>x.link===s.editor.link);
  return h`${draftSummary(o,impact)}<p>仅保存这一稿，不会交办、选用或对外发送。</p>
    <p>保存理由　${s.editor.reason}</p><footer>${action("返回修改","cancel")}
      ${action("确认保存"+o.label+"稿","commit","primary","","check")}</footer>`;
}

function error(s,e){
  if(app!==s)return;
  if([401,403].includes(e.status))return s.fail(e);
  const out=$("#sheet[open] .error")||$(".decision-main .error");
  if(out){out.textContent=e instanceof TypeError?"连接中断，请核对网络后重试。":e.message;out.scrollIntoView({block:"nearest"});}
  else notify(e.message);
}

const synced="本人编辑已同步 · 未保存为新稿，未送选";
function syncStatus(s,note){
  s.syncText=note;
  const el=$("[data-synced]");
  if(el&&s===app)el.textContent=note;
}
function synchronize(s,discard=false){
  clearTimeout(s.debounce);
  const run=async()=>{
    if(app!==s||!s.editor)return;
    const w=discard?null:{...s.editor};
    const rev=s.generation;
    if(!discard&&!s.dirty)return;
    try{
      const result=await api("sync",{inquiry:s.item.inquiry,basis:s.desk.basis,revision:s.desk.revision,
        view:{tab:"summary",working:w,link:w?.link||null}});
      if(app!==s)return;
      Object.assign(s.desk,result);
      if(s.generation!==rev)return;
      s.dirty=false;
      syncStatus(s,synced);
      s.trial=result.trial;
      if($("[data-estimate]"))$("[data-estimate]").innerHTML=estimate(s.trial);
      const out=$(".decision-main .error");
      if(out)out.textContent="";
    }catch(e){
      if(s.generation!==rev||app!==s)return;
      syncStatus(s,e.status===409?"另一端或核价依据已变化，原输入保留在此设备。请核对后刷新。":"仅此设备有修改 · 未同步，保留本页输入");
      if(!e.status&&$("[data-synced]"))$("[data-synced]").insertAdjacentHTML("beforeend",action("重试同步","retry","text","","sync"));
      throw e;
    }
  };
  s.queue=s.queue.then(run,run);
  return s.queue;
}

async function previewSave(s,f){
  const values=Object.fromEntries(new FormData(f));
  const edit=s.generation;
  if(!f.reportValidity())return;
  await synchronize(s);
  if(app!==s||s.dirty||edit!==s.generation)return;
  const data={id:s.item.inquiry,version:s.item.version,link:s.editor.link,edit_revision:s.desk.revision,
    ...values,valid_before:values.valid_before+":00+08:00"};
  await preview(s,"draft.save",data,"确认内部售价",impact=>previewContent(s,impact));
}
async function preview(s,name,data,title,view){
  const p=await api("actions/"+name+"/preview",{data});
  if(s!==app||s.dirty||data.edit_revision&&data.edit_revision!==s.desk.revision)return;
  s.staged={name,body:{key:crypto.randomUUID(),data,ticket:p.ticket}};
  modal(title,view(p.impact));
}

async function commit(s){
  const staged=s.staged;
  if(!staged)return;
  const r=await api("actions/"+staged.name+"/commit",staged.body);
  if(app!==s)return;
  s.staged=null;
  s.editor=null;
  s.comparing=false;
  s.dirty=false;
  $("#sheet").close();
  notify("已办理 · 回执 "+r.receipt.slice(0,8));
  await reload(s);
}

async function reload(s){
  const mine=++epoch;
  const id=location.pathname.startsWith("/decisions/")?location.pathname.split("/")[2]:"";
  const data=await api("board",id?{inquiry:id}:{});
  if(app!==s||epoch!==mine)return;
  Object.assign(s,data);
  if(data.item)history.replaceState({},"","/decisions/"+data.item.inquiry);
  const working=s.desk?.view?.working;
  s.editor=s.item?.seller&&s.item.options.some(o=>o.verified&&o.link===working?.link)?working:null;
  s.trial=s.desk?.trial;
  s.syncText=s.editor?synced:"";
  s.dirty=false;
  render(s);
}

async function choose(s,key,id){
  const d=s.item,o=d?.options.find(x=>x.link===id);
  switch(key){
    case "retry":return synchronize(s);
    case "basis":return o?basis(s,o):originalDialog(s,id);
    case "origin":return modal("客户原件 · 重量与运输要求",h`${[...new Set([s.q.checks.gross_kg?.link,s.q.checks.preference?.link])].filter(Boolean).map(i=>original(s,i))}`);
    case "evidence":return modal("核价交回 · "+d.checker,h`<div class="decision-proof">
       <p>${day(d.checked_at)}　当前计费条件按本票最新确认结果判断。</p>
       ${d.checks.map(c=>h`<h3>${c.code}　USD ${c.cost}</h3><small>核价回执 ${c.receipt}</small>${action("原始回价","basis","text",c.link)}`)}
       <small>交回回执 ${d.receipt}</small></div>`);
    case "edit":{
      const old=o.current||o.previous;
      s.editor={link:id,sale:old?.sale||"",valid_before:old?.valid_before>s.at&&old.valid_before<=o.valid_before?
        old.valid_before.slice(0,16):o.valid_before.slice(0,16),reason:"按本轮已核成本和预计时效调整内部售价"};
      s.trial=o.current?{profit:o.current.profit,vs_sale:"0",vs_prior:"0"}:o.trial;
      s.syncText="沿用上版数据供试算 · 尚未保存";
      s.dirty=true;
      render(s);
      $("#price-form [name=sale]").focus();$("#price-form [name=sale]").select();
      return;
    }
    case "discard":
      const form=$("#price-form");
      if(form)form.inert=true;
      try{if(s.desk.view?.working||s.dirty)await synchronize(s,true);}finally{if(form)form.inert=false;}
      if(s===app){s.editor=null;s.comparing=false;render(s);}
      return;
    case "compare":s.comparing=true;render(s);return;
    case "cancel":s.staged=null;$("#sheet").close();return;
    case "commit":return commit(s);
    case "refresh":{
      if(s.dirty&&!confirm("此设备有未同步的内容，放弃本地输入并读取最新结果？"))return;
      clearTimeout(s.debounce);
      await s.queue.catch(()=>{});
      return reload(s);
    }
  }
}

export async function open(me,fail){
  stop();
  const s=app={me,fail,events:new AbortController(),queue:Promise.resolve(),generation:0};
  const opts={signal:s.events.signal};
  document.addEventListener("input",event=>{
    if(!event.target.closest("#price-form"))return;
    const f=event.target.form;
    Object.assign(s.editor,Object.fromEntries(new FormData(f)));
    s.dirty=true;s.generation++;
    clearTimeout(s.debounce);
    syncStatus(s,"正在同步本人编辑…");
    $("[data-estimate]").innerHTML=h`<small>正在核算…</small>`;
    s.debounce=setTimeout(()=>synchronize(s).catch(e=>error(s,e)),300);
  },opts);
  document.addEventListener("submit",async event=>{
    const f=event.target;
    if(f.id!=="price-form")return;
    event.preventDefault();
    const b=f.querySelector('[type="submit"]');
    if(b.disabled)return;
    b.disabled=true;
    try{await previewSave(s,f);}catch(e){error(s,e);}finally{b.disabled=false;}
  },opts);
  document.addEventListener("click",async event=>{
    const b=event.target.closest("button[data-choice]");
    if(!b||b.disabled)return;
    b.disabled=true;
    try{await choose(s,b.dataset.choice,b.dataset.value);}catch(e){error(s,e);}finally{b.disabled=false;}
  },opts);
  window.addEventListener("beforeunload",e=>{if(s.dirty){e.preventDefault();e.returnValue="";}},opts);
  await reload(s);
}
