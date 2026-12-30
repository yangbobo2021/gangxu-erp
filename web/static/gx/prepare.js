// SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
// One private preparation on either surface. The only automatic effects here are reads.
import {$,api,h,icon,modal,notify,stamp,usageText,original} from "./ui.js";

const running=r=>["queued","running","stopping"].includes(r?.state);
const button=(text,act,cls="text")=>h`<button type="button" data-prep="${act}" class="${cls}">${text}</button>`;
const inquiry=s=>s.item?.inquiry||s.q?.id;
const ready=s=>s.run?.state==="ready"&&s.run?.result;
let active;

function applicable(s){
  if(!s.me.can_prepare||!s.q||!inquiry(s))return false;
  if(s.item)return s.item.seller||s.item.state==="accepted"||s.item.state==="returned";
  return s.q.owner_id===s.me.id||s.help?.some(t=>t.owner_id===s.me.id&&["accepted","done"].includes(t.state));
}
export function panel(s){
  if(!applicable(s))return;
  const grant=s.me.prepare?.person;
  return h`<section class="internal-assist" aria-label="本人工作助理">
    <div class="prep-head"><strong>${icon("spark",16)} 我的助理</strong>
    ${grant?h`<form data-run><input type="text" name="ask" required maxlength="240"
      aria-label="让助理帮我准备" autocomplete="off" placeholder="想查什么依据，或需要我准备什么？"
      value="${s.question?.id===inquiry(s)?s.question.text:""}"><button>开始准备</button></form>`:
      h`<span>可授权我核对资料、比较方案和草拟交接。只供你过目。</span>`}
    ${button(grant?"委托设置":"设置助理","permit")}</div>
    ${grant?h`<div class="prep-space" role="region" aria-label="本票准备进展与建议" tabindex="0">
      <div class="prep-error" role="alert"></div>
      <div data-prepared aria-live="polite">正在读取本票准备进展…</div>
    </div>`:h`<div class="prep-error" role="alert"></div>`}
  </section>`;
}

function result(s,r){
  if(!r.id)return h`<p class="prep-empty">当前没有可显示的准备结果。你可以继续办理，或请我核对本票依据。交给同事前仍由你确认。</p>`;
  const proposal=r.result, waiting=running(r);
  const facts=proposal?.readings||r.checked||[];
  const material=proposal?.state==="gap"?"还缺依据":proposal?.state==="unknown"?"暂时无法核清":"我的建议";
  const request=proposal?.kind==="request"&&proposal.available;
  const recipient=proposal?.person;
  const canReturn=s.coverage?.complete&&s.help?.[0].owner_id===s.me.id&&s.help[0].state==="accepted";
  const useText=proposal?.kind==="evidence"&&proposal.text.length<=240;
  const stage=waiting?r.steps?.length>1?"已查到依据，正在整理":"正在核对本票和你的委托":r.landing?"已确认":
      r.state==="stale"?"旧建议已停用":"助理准备已停止";
  const handoff=s.item?.seller&&s.item.state==="offered"&&s.item.review;
  const detail=r.state!=="stale"?r.detail:handoff?
    `已提交送选，等待${handoff.reviewer}接手。请核对下方交接记录，无需重复送选。`:
    "此前建议不再适用。请按当前业务进度和办理回执继续。";
  const history=(t,i)=>t.state==="ready"&&i===r.steps.length-1&&(r.state==="stale"||r.landing)?
    "当时仅生成建议，助理没有代你提交。":t.detail;
  return h`<div class="prep-result" data-state="${r.state}">
    ${proposal?h`<p><b>${material}${recipient?" · 拟交给"+recipient:""}</b>　${proposal.text}</p>`:
       h`<p><b>${stage}</b>　${detail} ${r.landing?"回执 "+r.landing.receipt.slice(0,8):""}</p>`}
    ${r.checked?h`<p>助理未能给出可靠结论。以下仅供你手工核对。</p>${facts.map(f=>h`<p>${f.summary}</p>`)}`:null}
    <div class="prep-links">
      ${waiting&&r.state!=="stopping"?button("停止并接管","stop"):null}
      ${proposal?.kind==="filter"?button(s.item?"到比选页核对筛选":"应用筛选","apply"):null}
      ${(request||useText&&s.can_request)&&!s.item?button("核对这次委托","apply"):null}
      ${useText&&canReturn?button("准备交回说明","apply"):null}
      ${proposal?.action==="buy.method"?button("核对分工建议","apply"):null}
      ${s.item&&useText&&proposal.focus&&proposal.state==="verified"&&s.item.seller?h`<small>仅供你参考，选用这份方案时可把说明带入送选。</small>`:null}
      ${proposal&&!s.item?h`<small>仅自己可见，未转交</small>`:null}
      <details><summary>${facts.length?"依据和":""}准备记录</summary>
        ${r.question?h`<p>${r.question}</p>`:null}
        ${facts.map(f=>h`<p><b>${f.title}</b>　${f.summary}</p>`)}
        ${facts.some(f=>f.origins.length)?button("核对本次引用的原件","sources"):null}
        ${(r.steps||[]).map((t,i)=>h`<p>${i+1}. ${history(t,i)} ${t.usage?h`<small>${t.usage.model||"已请求"} · ${usageText(t.usage)}</small>`:null}</p>`)}
        <small>本次准备 ${r.id.slice(0,8)} · 各步已返回用量共 ${r.tokens||0} Token</small>
      </details>
    </div>
  </div>`;
}

const present=p=>p===active&&p.panel.isConnected&&inquiry(p.s)===p.uid&&p.s.me.id===p.actor;
function fail(p,e){
  if(!present(p))return;
  $(".prep-space",p.panel)?.scrollTo(0,0);
  $(".prep-error",p.panel).textContent=e.message||"暂时无法查证。可继续手动办理。";
}
function show(p,res){
  clearTimeout(p.timer);
  if(!present(p))return;
  const box=$("[data-prepared]",p.panel);
  if(JSON.stringify(res)!==JSON.stringify(p.s.run)||!box.childElementCount){
    p.s.run=res;
    box.innerHTML=result(p.s,res);
    box.parentElement.scrollTop=0;
    // A user can open the handoff before this read returns. Keep their edits intact.
    const form=$("#handoff-form[data-step=send]"),slot=form&&$("[data-insert-draft]",form);
    if(slot){
      const o=p.s.item?.options.find(o=>o.link===form.dataset.link&&o.current?.id===slot.dataset.insertDraft);
      slot.innerHTML=o&&insertOption(p.s,o.code)||"";
    }
  }
  if(running(res))p.timer=setTimeout(()=>load(p),950);
}
async function load(p){
  if(!present(p)||p.busy)return;
  p.busy=true;
  try{
    const seq=p.seq, reply=await api("prepared",{inquiry:p.uid});
    if(present(p)&&seq===p.seq)show(p,reply);
  }catch(e){
    show(p,{});
    fail(p,e);
  }finally{p.busy=false;}
}
export function mount(s,apply){
  const root=$(".internal-assist");
  clearTimeout(active?.timer);
  s.run=null;
  active=null;
  if(!root)return;
  const p=active={s,panel:root,apply,actor:s.me.id,seq:0,uid:inquiry(s)};
  const f=$("[data-run]",root);
  if(f){
    f.addEventListener("input",()=>{s.question={id:p.uid,text:f.elements.ask.value};});
    f.addEventListener("submit",async e=>{
      e.preventDefault();
      e.stopPropagation();
      const question=f.elements.ask.value.trim();
      if(!present(p)||!question||p.asking)return;
      if(running(s.run))return fail(p,Error("这次准备还未结束，你可以先接管。"));
      p.asking=true;p.seq++;
      const submit=$("button",f);
      submit.disabled=true;
      $(".prep-error",root).textContent="";
      try{
        const key=p.last?.question===question?p.last.key:crypto.randomUUID();
        p.last={question,key};
        const res=await api("prepare",{question,key,inquiry:p.uid});
        if(!present(p))return;
        p.last=null;
        if(f.elements.ask.value.trim()===question){f.reset();f.elements.ask.value="";s.question=null;}
        show(p,res);
      }catch(e){fail(p,e);}
      finally{p.asking=false;submit.disabled=false;}
    });
    load(p);
  }
}

document.addEventListener("work-refreshed",()=>{
  if(active&&!running(active.s.run)&&!active.asking&&active.s.me.prepare?.person)load(active);
});

function grant(p){
  const g=p.s.me.prepare?.person;
  const until=new Date(Date.parse(p.s.at||p.s.me.at)+9*3600000).toISOString().slice(0,16);
  modal("我的内部工作助理",h`<div data-auth>
    <p>${p.s.me.name} · ${g?"委托至 "+stamp(g.until,true)+"（上海）":"尚未开启"}</p>
    <p>仅用本人获准的虚构询价、回价摘要、姓名和提问。向获准的模型请求可能产生费用。不会代你确认、转交或联系客户。</p>
    <label>截止时间 · 上海<input type="datetime-local" name="until" required value="${g?.until?.slice(0,16)||until}"></label>
    <label class="scope-check"><input type="checkbox" name="automatic" ${g?.automatic?"checked":""}> 收到核价交回、接手核价或客户条件变化时主动准备</label>
    <p>撤回后在途结果不再采用。读信委托单独管理。</p>
    <footer>${g?button("撤回内部准备委托","revoke"):null}${button("核对委托范围","grant","primary")}</footer>
  </div>`);
}

async function permission(p,act){
  if(act==="accept"){
    const rec=await api("actions/work.delegate/commit",p.preview);
    if(!present(p))return;
    const me=await api("me");
    if(!present(p)||me.id!==p.actor)return;
    $("#sheet").close();
    p.s.me=me;
    p.panel.outerHTML=String(panel(p.s));
    mount(p.s,p.apply);
    notify(me.prepare?.person?"内部准备委托已保存":"内部准备委托已撤回",rec.receipt);
    return;
  }
  const stop=act==="revoke", until=$("[data-auth] [name=until]");
  if(!stop&&!until.reportValidity())return;
  const data={until:stop?null:until.value+":00+08:00",automatic:!stop&&$("[data-auth] [name=automatic]").checked,
    reason:stop?"本人撤回内部准备委托":"本人限时委托准备内部工作"};
  const res=await api("actions/work.delegate/preview",{data});
  if(!present(p))return;
  const next=res.impact.after;
  p.preview={data,key:crypto.randomUUID(),ticket:res.ticket};
  modal(res.title,h`<p>${p.s.me.name} · ${next.until?(next.automatic?"允许主动准备":"仅当我提问时准备")+"，至 "+stamp(next.until,true):"停止内部准备"}</p>
    <p>${next.scope}</p><p>${res.impact.effect}</p>
    <footer>${button("返回设置","permit")}${button(stop?"确认撤回":"确认委托","accept","primary")}</footer>`);
}

export function insertOption(s,code){
  const r=ready(s);
  if(r?.kind==="evidence"&&r.state==="verified"&&r.focus===code&&r.text?.length<=240)
    return h`<div>${button("填入助理说明","fill")}<small> 将替换当前说明，确认送选前仍可修改。</small></div>`;
}

export function binding(s,action,data,form){
  const r=ready(s);
  if(!r||!s.run.id||form?.dataset.preparedBy!==s.run.id)return {};
  if(action==="buy.request"){
    const changed=r.to&&r.to!==data.to||JSON.stringify([...(r.targets||[])].sort())!==JSON.stringify([...(data.targets||[])].sort());
    if(changed&&data.reason===r.text)throw Error("核价范围或接收人已改，请按新的安排修改办理原因。");
    if(changed)return {};
  }
  if(data.reason!==r.text)return {};
  return {preparation:s.run.id};
}

document.addEventListener("click",async e=>{
  const b=e.target.closest("[data-prep]"), p=active;
  if(!b||!p||!present(p)||b.disabled)return;
  b.disabled=true;
  const act=b.dataset.prep,s=p.s;
  try{
    if(act==="permit")return grant(p);
    if(["grant","accept","revoke"].includes(act))return await permission(p,act);
    const run=s.run;
    if(!run?.id)throw Error("请重新核对本票准备。");
    if(act==="stop"){p.seq++;return show(p,await api("takeover",{id:run.id}));}
    const now=await api("prepared",{inquiry:p.uid});
    if(!present(p)||s.run?.id!==run.id)return;
    show(p,now);
    if(act==="sources"){
      const facts=now.result?.readings||now.checked;
      if(now.id!==run.id||!facts||JSON.stringify(facts)!==JSON.stringify(run.result?.readings||run.checked))
        throw Error("本次依据已变化，请重新核对。");
      const {rows}=await api("query",{topic:"mail",object:p.uid});
      if(!present(p)||s.run?.id!==now.id||$("#sheet").open)return;
      const refs=new Map(facts.flatMap(f=>f.origins).map(o=>[JSON.stringify([o.link,o.sha,o.version]),o]));
      modal("本次准备引用的原件",h`<div class="decision-proof">
        ${[...refs.values()].map(o=>{
          const doc=rows.find(d=>d.id===o.link&&d.sha===o.sha&&d.version===o.version);
          return doc?original({docs:rows},doc.id):h`<p>这份依据没有匹配的可见关联原件。待关联的补证请在采购比选中核对。</p>`;
        })}</div>`);
      return;
    }
    if(now.id!==run.id||!ready(s))throw Error("准备依据已变，请按本票最新情况核实。");
    if(act==="fill"){
      const f=$("#handoff-form");
      if(!f||!b.isConnected||!insertOption(s,s.item.options.find(o=>o.link===f.dataset.link)?.code))return;
      f.elements.reason.value=s.run.result.text;
      f.dataset.preparedBy=run.id;
      f.elements.reason.focus();
    }
    if(act==="apply")await p.apply(s.run);
  }catch(err){
    if($("#sheet").open){
      const msg=$("#sheet .error")||$("#sheet").appendChild(document.createElement("p"));
      msg.className="error";msg.textContent=err.message;
    }else fail(p,err);
  }finally{b.disabled=false;}
});
