// SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
// Show the real recipient and both deadlines before a colleague is asked to act.
import {h,button,field,pick,reasonInput,suggestedTime,modal,stamp,facts} from "./ui.js";
const go=(text,name,cls="")=>button(text,"office",cls,name);
const people=rows=>rows.map(x=>[x.id,x.name]);
const active=s=>s.help.find(r=>["accepted","offered"].includes(r.state));

export function context(s){
  const {q,method:m,cover:c,me}=s;
  if(c){
    const mine=q.owner_id===me.id, sent=!!c.scope.placed, offered=c.state==="offered";
    const late=Date.parse(c.due_at)<=Date.parse(me.at);
    const offer=offered?go("接下代办","accept","primary"):!sent?go("替"+c.principal+"请"+c.buyer+"核价","ask","primary"):null;
    return h`<section class="case-step" data-cover><div>
      <h2>${sent?"已提请 "+c.buyer+" 核价":late?"代办时间已到":offered?(mine?"等待 "+c.worker+" 接手代办":"是否替 "+c.principal+" 提请一次核价？"):"由 "+c.worker+" 代办本次提请"}</h2>
      <p>${q.reference} · 仅可请 ${c.buyer} 核价。${c.principal} 仍负责客户，原期限不变。${sent?"不能再次提请，交还代办不影响已发出的核价邀请。":""}</p>
      <p>代办到 ${stamp(c.due_at,true)} · 核价须在 ${stamp(c.scope.due_at,true)} 前交回 ${q.owner}（上海）</p>
      ${c.note?h`<p>${c.principal} 的交代 · ${c.note}</p>`:null}
      <div class="actions">${mine?go("返岗接回","recall"):h`${late?null:offer}${offered?go("拒绝代办","decline"):go("交还代办","release")}`}</div>
    </div></section>`;
  }
  if(!m||!["summary","compare"].includes(s.tab))return;
  const worker=m.people.find(x=>x.id===m.example?.to);
  const canOffer=s.can_request&&s.standins?.length>0&&m.people.length&&!m.full_price&&me.actions.includes("cover.offer")&&!q.pending_id&&!q.missing.length;
  const canSave=worker&&!m.full_price, stored=m.saved?.active;
  if(!canOffer&&!canSave&&!stored)return;
  return h`<div class="work-terms">
    ${stored?h`<div><b>${m.suggested?"按你的习惯，建议请 "+m.saved.person+" 核价":"本次不套用个人建议"}</b>
      <small>${q.customer} · ${m.scope}${m.saved.maximum?" · 不超过 "+Number(m.saved.maximum)+" kg":""}。你仍可只改这一票。</small></div>`:null}
    <div class="actions">
      ${canSave?go("设置我的分工建议","keep","text"):null}
      ${stored?go("停用分工建议","stop","text"):null}
      ${canOffer?go("请同事临时代办","offer","text"):null}
    </div>
  </div>`;
}

const labels={offer:"临时代办一次提请",accept:"接下代办",ask:"代为请同事核价",decline:"拒绝代办",release:"交还代办",recall:"返岗接回",withdraw:"收回核价委托",keep:"设置我的分工建议",stop:"停用分工建议"};
export function form(s,name){
  const {cover:c,method:m,me,q}=s, r=active(s);
  const person=m?.people.find(x=>x.id===m.example?.to);
  const offer=name==="offer", apply=name==="keep", stop=name==="stop", withdraw=name==="withdraw";
  const reason=apply?"仅参考本人已完成的分工，逐票确认":stop?"以后不再建议此分工":withdraw?"收回本次交办，重新核对范围和人选":
    offer?"请在期限内替我向指定同事提请核价，客户由我负责。":name==="ask"?"请按现有回价核实费用并交给"+q.owner+"，不联系供应商。":
      name==="decline"?"":"只办理本次代办，客户仍由"+q.owner+"负责。";
  const due=q.promise_due||q.due_at;
  modal(labels[name],h`<form data-office="${name}">
    <p>${q.reference} · ${q.customer} · ${q.owner} 对客</p>
    ${offer?h`<p>只替你请指定同事核价一次。代办人不能查成本或定价。代办截止不晚于核价交回时间。</p>
      ${pick("代办人","to",people(s.standins))}${pick("请谁核价","buyer",people(m.people))}
      ${field("代办至 · 上海","until",suggestedTime(me.at,15,due),"datetime-local")}
      ${field("核价交回 · 上海","due_at",suggestedTime(me.at,30,due),"datetime-local")}`:
      apply||stop?h`<p>${stop?"停止建议 "+m.saved.person:"本次由你选择了 "+person.name+"，该同事已交回核价。要为以后的同类询价保留这份分工建议吗？"}</p>
      <p>${q.customer} · ${m.scope}。只建议人选，不复制旧核价或确认，不自动派发。</p>
      ${apply?h`<label>毛重上限（kg，可留空）<input type="number" name="maximum" min="0.001" step="0.001" value="${m.saved?.maximum||""}"></label>`:null}`:
      withdraw?h`<p>收回 ${r.pending||r.owner} 的本次核价。保留已核实记录，未交齐不算完成。客户仍由你负责。</p>`:
      h`<p>仅请 ${c.buyer} 核对本票。代办至 ${stamp(c.due_at,true)}，核价至 ${stamp(c.scope.due_at,true)}。${c.scope.placed?"已提请的核价继续有效。":""}</p>`}
    ${reasonInput(name==="ask"?"给核价人的说明":"办理原因",reason)}
    <footer><button class="primary">预览变化</button></footer>
  </form>`);
}

export function params(s,f){
  const decision=f.dataset.office,{method:m,cover:c,q}=s,{reason,...v}=Object.fromEntries(new FormData(f));
  if(decision==="keep"||decision==="stop"){
    const source=decision==="keep"?m.example:{id:m.saved.source,version:m.source_version};
    return ["buy.method",{id:source.id,version:source.version,reason,revision:m.saved?.version||0,choice:decision,maximum:v.maximum||null}];
  }
  if(decision==="offer")return ["cover.offer",{id:q.id,version:q.version,to:Number(v.to),buyer:Number(v.buyer),until:v.until+":00+08:00",due_at:v.due_at+":00+08:00",reason}];
  if(decision==="withdraw"){
    const r=active(s);
    return ["buy.recall",{id:r.id,version:r.version,reason}];
  }
  return ["cover.handle",{id:c.job,version:c.version,inquiry:q.id,decision,reason}];
}

export function preview(name,i){
  const c=i.before||{},scope=c.scope||i.scope;
  return h`<p>${i.effect||scope.requirement}</p>
    ${facts([["客户参考",scope.reference],["对客主责",i.contact_owner],["本次办理",i.to||c.worker||c.pending||c.owner],
        ["核价同事",i.buyer||c.buyer||c.pending||c.owner],
        ...(name==="buy.recall"?[]:[["代办至",stamp(i.until||c.due_at,true)]]),
        ["核价交回",stamp(scope.due_at||i.due_at||c.due_at,true)]])}
    <p>只影响本票，原客户期限不变，不会联系客户或供应商。${c.scope?.placed?"已经提请的核价仍在进行。":""}</p>`;
}
