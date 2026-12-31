// SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
import {h,$,api,icon,modal,notify,clearNotice,stamp,facts,suggestedTime} from "./ui.js";
import {cmd,layout,sourceName,coverage,mailWarning,queue,letters,people,label,text,log,followUp,questionFor,excerpts} from "./intake-view.js";

let s, timer, generation=0, staged;
const objectURLs=[];
const mobile=()=>window.matchMedia("(max-width: 920px)").matches;
const fields=["route","cargo","boxes","gross_kg","volume_cbm","ready_at","service","preference"];
const pathId=()=>location.pathname.split("/")[2]||null;
const cleanup=()=>{while(objectURLs.length)URL.revokeObjectURL(objectURLs.pop());};

export function stop(){
  generation++;
  clearInterval(timer);
  cleanup();
  s=staged=null;
}

function snapshot(data){
  return JSON.stringify([data.me.id,data.me.role,data.me.members,data.coverage?.version,data.coverage?.complete,
    data.records,data.item?.party,data.item?.schedule,data.item?.issues,data.item?.materials.map(m=>m.party)]);
}

export async function open(me,fail){
  stop();
  s={me,fail,mode:mobile()&&!pathId()?"queue":"top",term:"",filter:"all",dirty:false};
  const active=s;
  await refresh(pathId());
  if(s===active)timer=setInterval(()=>poll().catch(error=>{if(s===active)fail(error);}),8000);
}

function showCoverage(c){
  s.coverage=c;
  $("#mail-status").innerHTML=coverage(c);
  for(const node of document.querySelectorAll("[data-mail-warning]"))node.innerHTML=h`${mailWarning(c)}`;
}

// A change elsewhere in the queue must not invalidate this person's confirmation.
function changedItem(before,now){
  return before?.id!==now?.id||before?.version!==now?.version||
    before?.current?.version!==now?.current?.version||
    JSON.stringify(before?.materials.map(m=>m.document))!==JSON.stringify(now?.materials.map(m=>m.document));
}

function pausePreview(reason=""){
  const box=$("#sheet[open] .in-preview");
  if(!box||!staged||(!reason&&(staged.sent||!["intake.confirm","intake.decide","intake.wait","intake.unchanged"].includes(staged.name))))return;
  // A reply may arrive while the pointer is already over Confirm. Keep the outcome
  // available after reopening the letter, even when no request reached the server.
  const reminder=staged.name==="intake.wait";
  if(reminder)s.reminderResult=stamp(staged.data.next_check,true)+" · "+(reason||"本次未设置提醒。");
  staged=null;
  $(".in-final",box)?.remove();
  if(reminder){
    $("footer",box).remove();
    $(".preview-purpose",box).innerHTML=h`<strong role="alert" tabindex="-1">${reason?"":"本票有新资料，原确认已暂停。"}${s.reminderResult}</strong><br>
      ${cmd("recheck","核对新资料","","primary")}`;
    $("[role=alert]",box).focus();
    return;
  }
  $("footer",box).innerHTML=h`<strong role="alert">${reason||"本票有新资料，原确认已暂停。请对照原输入重新核对。"}</strong>
    ${cmd("recheck","核对新资料","","primary")}`;
  $("[data-in=recheck]",box).focus();
}

async function poll(){
  if(!s||document.hidden||!$("#inbox")||s.polling||s.refreshing)return;
  const active=s;
  const guard=generation;
  active.polling=true;
  try{
    const data=await api("inbox",{item:active.item?.id});
    if(s!==active||guard!==generation)return;
    if(data.me.id!==active.me.id||data.me.role!==active.me.role){
      stop();
      $("#app").replaceChildren();$("#sheet").close();location.reload();return;
    }
    showCoverage(data.coverage);
    s.me.at=data.me.at;
    if(snapshot(data)!==s.signature){
      if(s.dirty||$("#sheet").open||document.activeElement?.closest("#in-edit,#in-search")){
        s.recheck=changedItem(s.item,data.item);
        const watching=data.item&&s.item?.id===data.item.id&&data.item.owner_id!==s.me.id&&data.item.pending_id!==s.me.id;
        $("#in-new span").textContent=!s.recheck?"收件列表有更新":watching?data.item.owner+" 跟进中，可查看最新进度":"本票有新资料，请重新核对";
        $("#in-new").hidden=false;
        if(s.recheck)pausePreview();
      }else{
        const sameMaterials=data.item?.materials.length===s.item?.materials.length;
        const position=$(".in-scroll")?.scrollTop;
        // A later event supersedes the success banner. The receipt stays in history.
        if(data.item?.id!==s.item?.id||data.item?.version!==s.item?.version||
          data.events?.at(-1)?.receipt!==s.events?.at(-1)?.receipt||
          data.item?.schedule?.follow_due||data.item?.schedule?.late){
          if(s.receipt)clearNotice();
          s.receipt=null;
        }
        apply(data,false);
        if(position&&sameMaterials&&$(".in-scroll"))$(".in-scroll").scrollTop=position;
      }
    }
  }finally{active.polling=false;}
}

// Carry only local text from an unchanged, still-visible source. Never carry approval.
function reconcileInputs(before,oldForm){
  const d=s.item, form=$("#in-edit");
  if(!form||!d||before.id!==d.id||before.inquiry!==d.inquiry||before.owner_id!==d.owner_id||
      before.pending_id!==d.pending_id||d.owner_id!==s.me.id){
    notify("办理范围已变化，请核对当前主责和原件。");
    return;
  }
  const originals=before.materials.filter(m=>before.available.includes(m.document));
  if(!originals.every(m=>m.sha&&d.available.includes(m.document)&&
      d.materials.some(n=>n.document===m.document&&n.intact&&n.sha===m.sha))){
    notify("原件范围已变，请按当前可用原件重新核实。");
    return;
  }
  const kept=[], aside=[];
  for(const k of fields){
    const previous=oldForm.elements[k], field=form.elements[k];
    if(!previous||!field)continue;
    form.elements["use_"+k].checked=false;
    if(!previous.value||previous.value===previous.defaultValue)continue;
    const ref=oldForm.elements["src_"+k].value;
    const src=form.elements["src_"+k];
    if(!ref||!Array.from(src.options).some(o=>o.value===ref))continue;
    if(d.issues.length||d.draft.differences?.[k]||d.draft.suggestions[k]){
      if(field.value!==previous.value)aside.push(label(k)+" "+text(k,previous.value));
      continue;
    }
    field.value=previous.value;
    src.value=ref;
    const section=field.closest("details");
    if(section)section.open=true;
    kept.push(label(k));
  }
  const message=h`<div class="in-scope in-refresh" role="status"><strong>请按新原件重新勾选</strong>
    ${kept.length?h`<p>保留手填待核 · ${kept.join("、")}</p>`:null}
    ${aside.length?h`<p>原输入仅供对照 · ${aside.join("、")}</p>`:null}
    ${oldForm.elements.reason.value?h`<p>上次核对依据 · ${oldForm.elements.reason.value}</p>`:null}
    <small>未提交，未沿用之前的勾选。核实新内容后再预览。</small></div>`;
  form.insertAdjacentHTML("afterbegin",String(message));
  s.dirty=true;
  if(mobile())switchMode("top");
}

async function refresh(id,receipt=null,keep=false){
  const before=s.item, prior=keep&&s.dirty&&$("#in-edit");
  const guard=++generation;
  const current=$("#inbox #work");
  s.refreshing=true;
  if(current)current.inert=true;
  let data;
  try{data=await api("inbox",{item:id});}
  finally{
    if(s&&guard===generation){
      s.refreshing=false;
      if(current)current.inert=false;
    }
  }
  if(guard!==generation||!s)return;
  if(s.me.id!==data.me.id||s.me.role!==data.me.role){
    stop();
    $("#app").replaceChildren();$("#sheet").close();location.reload();return;
  }
  if(id&&data.item?.id!==id){
    notify("原事项已不可用，请核实当前权限。");
    history.replaceState({},"","/inbox/");
  }
  if(prior&&snapshot(data)===s.signature){
    s.me.at=data.me.at;
    showCoverage(data.coverage);
    $("#in-new").hidden=true;
    notify(data.coverage&&!data.coverage.complete?"已保留本次输入。尚未核实全部新信，请先核对邮箱。":"本次收件记录没有变化，已保留输入。");
    return;
  }
  const unchanged=keep&&id&&data.item?.id===id&&snapshot(data)===s.signature;
  if(s.receipt&&!receipt)clearNotice();
  s.receipt=receipt;
  apply(data,true);
  if(unchanged)notify(data.coverage&&!data.coverage.complete?"收件记录未变，尚未核实全部新信，请先核对邮箱。":"已刷新。当前收件记录没有变化。");
  if(prior){reconcileInputs(before,prior);reviewProgress();}
}

function apply(data,reset){
  s.recheck=false;
  s.signature=snapshot(data);
  const previous=s.item?.id, newLetter=(s.item?.materials.length||0)<(data.item?.materials.length||0);
  if(s.receipt||previous!==data.item?.id||data.item?.owner_id!==data.me.id)s.reminderResult=null;
  Object.assign(s,data);
  s.dirty=false;
  if(reset||newLetter||previous!==data.item?.id){
    s.focus=null;
    s.letter=Math.max(0,(s.item?.materials.length||1)-1);
    if(s.item?.materials[s.letter]?.sealed){
      const idx=s.item.materials.findIndex(m=>!m.sealed);
      if(idx>=0)s.letter=idx;
    }
  }
  // Pin the automatically opened desktop letter too. Another ticket can become first after handoff.
  if(s.item&&s.mode!=="queue"&&!pathId())history.replaceState({},"","/inbox/"+s.item.id);
  document.title=(s.item?.reference||"主动收件")+" · 港序";
  cleanup();
  $("#app").innerHTML=layout(s);
  reviewProgress();
  document.dispatchEvent(new Event("inbox-updated"));
  loadImages();
}

function loadImages(){
  for(const node of document.querySelectorAll(".in-photo")){
    if(!["image/jpeg","image/png"].includes(node.dataset.mime))continue;
    fetch(node.dataset.path,{cache:"no-store"}).then(async r=>{
      if(!r.ok)throw new Error();
      const data=await r.arrayBuffer();
      if(!node.isConnected)return;
      node.src=URL.createObjectURL(new Blob([data],{type:node.dataset.mime}));
      objectURLs.push(node.src);
    }).catch(()=>{node.alt="无法访问原图，请刷新核对权限。";});
  }
}

function switchMode(key){
  s.mode=key;$("#inbox").dataset.mode=key;
  for(const btn of document.querySelectorAll("[data-in=mode]"))btn.classList.toggle("current",btn.dataset.key===key);
  if(mobile())window.scrollTo(0,0);
}

function focusPanel(key){
  switchMode(key);
  const target=$(key==="mail"?".in-mails":".in-review");
  target.focus({preventScroll:true});
  target.scrollIntoView({block:"start"});
}

function showLetter(index,focus){
  if(index<0)return;
  s.letter=index;
  s.focus=focus;
  cleanup();
  $(".in-mails").innerHTML=letters(s);
  loadImages();
  switchMode("mail");
  if(!focus)focusPanel("mail");
  const highlight=$("#in-highlight")||document.getElementById("loc-"+focus?.source);
  if(focus&&highlight)highlight.scrollIntoView({block:"center",behavior:"smooth"});
}

const dirtyCheck=()=>!s.dirty||window.confirm("有尚未保存的修改，继续将放弃这些输入。");
const split=k=>$("#in-edit").elements["src_"+k].value.split(":");
const take=(c,mode)=>({field:c.field,mode,value:c.value,document:c.document,source:c.source});
const formData=f=>Object.fromEntries(new FormData(f));
const when=x=>x+(x.length===16?":00":"")+"+08:00";

function bulkFields(f){
  return fields.filter(k=>!f.elements[k].closest("details:not([open])")&&f.elements[k].value.trim());
}
document.addEventListener("toggle",e=>{
  if(e.target.matches("#in-edit .in-extra"))reviewProgress();
},true);
function reviewProgress(){
  const f=$("#in-edit");
  if(!f)return;
  const checked=fields.filter(k=>f.elements["use_"+k].checked);
  const open=fields.filter(k=>!f.elements[k].value.trim());
  const count=checked.filter(k=>k!=="preference").length;
  const total=bulkFields(f).length;
  $(".in-bulk-scope",f).textContent=total?"请逐项核实后再用，将勾选展开的 "+total+" 项。":"请先填写要核实的资料。";
  for(const hint of f.querySelectorAll(".in-check-note")){
    const row=hint.closest(".in-field"),box=$(".in-check input",row);
    const pending=row.dataset.excerpt&&!box.checked&&$(".in-value input",row).value.trim();
    hint.textContent=pending?"核实后勾选":"";
    if(pending)box.setAttribute("aria-describedby",hint.id);
    else box.removeAttribute("aria-describedby");
  }
  $(".in-progress-row",f).textContent="已勾选 "+checked.length+" 项"+
    (!s.item.inquiry&&open.length?" · 待填 "+open.map(label).join("、"):"")+
    (s.item.inquiry&&!checked.length?" · 只存原件，不改登记值":
      f.elements.reuse.checked?" · 核价可用 "+count+" 项":" · 核价可用 0 项，仍须复核");
  const change=$(".in-change-summary",f);
  if(change){
    const d=s.item;
    const show=checked.length?checked:fields.filter(k=>d.draft.suggestions[k]&&f.elements[k].value.trim());
    const changes=show.map(k=>label(k)+" "+text(k,d.current?.[k])+" → "+text(k,f.elements[k].value));
    const scope=checked.length?(f.elements.reuse.checked?"确认后用于重新核价，不恢复旧报价。":"确认后仍需复核，不恢复旧报价。"):"尚未勾选，确认只存原件，不改原值。";
    change.textContent=changes.length?d.reference+" · "+(checked.length?"请核对 ":"待选择 ")+changes.join("，")+"。"+scope:"";
  }
  if(f.dataset.note&&f.elements.reason.value===f.dataset.note&&f.dataset.note!==noteFor(f)){
    f.elements.reason.value="";
    delete f.dataset.note;
  }
}

function noteFor(f){
  const grouped=new Map(),differences=[];
  for(const k of fields){
    if(!f.elements["use_"+k].checked)continue;
    const selected=f.elements["src_"+k].selectedOptions[0];
    if(!selected||!f.elements[k].value.trim())continue;
    const name=selected.textContent.trim();
    if(!grouped.has(name))grouped.set(name,[]);
    grouped.get(name).push(label(k));
    const group=s.item.draft.differences?.[k];
    if(!group||group.unresolved)continue;
    const choices=group.candidates.filter(x=>!x.prior);
    const chosen=text(k,f.elements[k].value.trim());
    if(!choices.some(x=>selected.value===x.document+":"+x.source&&!x.rejected&&text(k,x.value)===chosen))continue;
    const values=[...new Set(choices.map(x=>text(k,x.value)))];
    if(values.length>1)differences.push(label(k)+"原有 "+values.join("、")+"，本次选用 "+chosen+"（"+name+"）");
  }
  if(!grouped.size&&s.item.inquiry&&!fields.some(k=>f.elements["use_"+k].checked)){
    const originals=new FormData(f).getAll("original");
    if(originals.length)return "只核对并保存所选来件（"+originals.length+" 份），未采用新值。";
  }
  const sources=[...grouped].map(([source,names])=>names.join("、")+"按来件 "+source+" 核对");
  return sources.concat(differences).join("。");
}

function decide(f,final){
  const d=s.item, form=formData(f);
  const choices=[];
  for(const k of fields){
    if(!form["use_"+k])continue;
    const [document,source]=split(k);
    const value=form[k].trim();
    if(!value||!document||!source)throw new Error("请检查"+label(k)+"及原文位置。");
    const raw=k==="ready_at"?when(value):value;
    const suggested=d.draft.options.some(o=>o.field===k&&o.document===document&&o.source===source&&o.value===raw&&!o.prior);
    choices.push({field:k,document,source,value:raw,mode:suggested?"accept":"manual"});
  }
  if(!final&&!choices.length)throw new Error("请至少勾选一项已核实的字段。");
  const data={id:d.id,version:d.version,reason:form.reason,choices};
  if(final){
    data.documents=d.inquiry?new FormData(f).getAll("original"):d.available;
    if(!data.documents.length)throw new Error("请选择本次要关联的原件。");
    if(form.assignee)data.to=Number(form.assignee);
    if(form.reuse)data.for_pricing=choices.map(c=>c.field).filter(k=>k!=="preference");
  }
  return data;
}

function question(d){
  return h`<section class="in-question"><div class="in-flex"><b>给客户的询问草稿</b>
    ${cmd("copy-question","复制草稿","","in-small")}</div>
    <p tabindex="0" id="in-wording">${questionFor(d)}</p>
    <small role="status">仅供演练，不要联系真实客户。系统不会发信。</small></section>`;
}

function showInput(title,mode,extra,key="",reason=""){
  modal(title,h`<form class="in-form" data-inbox="${mode}" data-key="${key}">
    ${extra}<label>办理依据${mode==="wait"?" · 内部记录，不会发给客户":""}<textarea aria-label="办理依据" name="reason" rows="3" required maxlength="240" placeholder="说明原因或凭据">${reason}</textarea></label>
    <footer>${cmd("cancel","取消")}<button class="primary">预览变化 ${icon("chevron")}</button></footer>
  </form>`);
}

async function preview(name,data,back){
  const guard=generation;
  const result=await api("actions/"+name+"/preview",{data});
  if(!s||guard!==generation)return;
  const p=result.impact;
  const detail=p.register||p;
  const choices=data.choices||[];
  const scope=(p.selected||[]).map(id=>s.item.materials.find(x=>x.document===id)?.subject).filter(Boolean);
  const changes=p.values?Object.entries(p.values).map(([field,value])=>({field,value,mode:"accept"})):choices;
  const next=p.pending||p.next_owner||detail.pending;
  const focus=s.item?.reference;
  const hand=(name==="intake.transfer"?data.decision:({"inquiry.accept":"accept","inquiry.assign":"offer","inquiry.decline":"decline"})[name]);
  const handoff={
    accept:"接手后你负责跟进和回复客户。本次只更新内部分工，不向客户发信。",
    offer:"只发出接手邀请。对方接手前仍由原负责人跟进。",
    decline:"退回邀请后仍由原负责人跟进。"
  }[hand];
  staged={name,data,ticket:result.ticket,back,key:crypto.randomUUID(),title:result.title};
  const invitation=p.register?(next?"登记并邀请"+next+"接手":"登记，暂由本人跟进"):"";
  const receiptTitle=invitation||result.title;
  const review=name==="intake.confirm";
  modal(receiptTitle,h`<div class="in-preview">
    ${review?h`<section class="in-counts">
      <b>${p.reference} · ${p.register?"登记":"本次更新"} ${changes.length} 项 · 核价时可沿用 ${p.reuse.length} 项</b>
      ${!p.reuse.length&&changes.length?h`<p>${data.for_pricing?"本次没有可直接用于核价的项目。":"未勾选允许核价使用。确认后保存所选值，核价前仍须复核。可返回编辑调整。"}</p>`:null}
      ${!p.register?h`<p>${changes.length?"本次只改下列项目。需按新依据重新核价，不恢复旧报价。":"只保存原件，不改登记内容。"}</p>`:null}
      ${p.remaining.length?h`<p>销售还要核对 ${p.remaining.length} 项 · ${p.remaining.map(label).join("、")}。</p>`:h`<p>本步没有待核的运输资料。运费和其他限制请另行核对。</p>`}
      ${p.remaining.includes("preference")?h`<p>客户要求须单独判断是否允许中转。</p>`:null}
      <small>请向下核对${changes.length?"全部 "+changes.length+" 项和":""}交接范围，再决定是否确认。</small>
    </section>`:null}
    ${name==="intake.unchanged"?h`<blockquote>${p.text}</blockquote><b>确认上面是完整原话，客户没有更改任何条件。</b>`:null}
    ${name==="intake.wait"?h`<p class="preview-purpose"><b>${p.owner} · ${p.previous_follow?"跟进时间从 "+stamp(p.previous_follow,true)+" 改到 ":"请在 "}${stamp(p.next_check,true)} ${p.previous_follow?"":"跟进"}</b><br>只在工作台提醒，不发信、${s.item.inquiry?"不改询价":"不登记"}。${p.next_check>=p.due_at?"提醒不早于原期限，请先处理到期事项。":""}</p>`:
      name==="intake.confirm"?h`<p class="preview-purpose">${p.register?(next?"登记后邀请 "+next+" 跟进。对方接手前，仍由你负责。":"登记后仍由你跟进，可继续办理或邀请同事接手。"):"将选中的来件补入原询价。核实后请检查哪些运价和报价要重做，负责人不变。"}</p>`:null}
    ${handoff?h`<p class="preview-purpose">${focus} · ${handoff}原回复期限 ${stamp(s.item.due_at,true)} 不变。</p>`:null}
    ${handoff&&p.follow_up?h`<p class="preview-purpose">${p.follow_up}</p>`:null}
    ${name==="intake.decide"&&!choices.some(x=>x.mode==="reject")?h`<p class="preview-purpose">只保存本次勾选的内容和依据。不派发、不授权核价。正式办理时需另选负责人和使用范围。</p>`:null}
    ${name==="intake.decide"&&choices.some(x=>x.mode==="reject")?h`<p class="in-amber">只排除 ${sourceName(s.item,choices.find(x=>x.mode==="reject"))} 的指定数值。其他来源不受影响，不退回邮件、不发信。</p>`:null}
    ${review||handoff?null:h`<p>${result.rule}</p>`}
    ${name==="intake.delegate"?facts([["委托人",s.me.name],["办理范围",p.after.scope],["截止",p.after.until?stamp(p.after.until,true):"立即撤销"]]):
      name==="intake.takeover"?facts([["原件",p.subject],["主责",p.owner],["结果",p.impact]]):facts([...(p.reference?[["客户参考",p.reference]]:[]),["当前主责",p.owner||p.duty||s.item?.owner],["原始到件",stamp(detail.received_at||s.item?.received_at,true)],
       ...(p.due_at?[["回复期限",stamp(p.due_at,true)]]:[]),
       ...(next?[[p.pending||detail.pending?"待接手人":"确认后主责",next]]:[]),
       ...(p.next_check&&name!=="intake.wait"?[["检查时间",stamp(p.next_check,true)]]:[])])}
    ${scope.length?h`<p>本次原件 · ${scope.join("、")}</p>`:null}
    ${p.retained?.length?h`<p>另有 ${p.retained.length} 份原件保持待核。</p>`:null}
    ${p.prior_sha||p.sha?h`<details><summary>查看原件标识</summary>
      ${p.prior_sha?h`<small>对照原信 ${p.prior_sha}</small>`:null}
      ${p.sha?h`<small>原件指纹 ${p.sha}</small>`:null}</details>`:null}
    <div class="in-summary">${changes.map(x=>h`<div><span>${label(x.field)}</span><b>${x.mode==="reject"?"排除 ":""}${p.before?.[x.field]!=null?text(x.field,p.before[x.field])+" → ":""}${text(x.field,x.value)}</b></div>`)}</div>
    ${review?h`<section class="in-reuse"><small>${p.independent}</small>
      ${p.reuse.length?h`<details><summary>核价可沿用的依据 · 同时核实 ${p.reuse.length} 项</summary>
      ${p.reuse.map(x=>h`<details><summary>${x.label} · ${text(x.field,x.value)} · ${x.reviewer}</summary>
        <p>${s.item.materials.find(m=>m.document===x.document)?.subject} · ${x.source==="body"?"正文":"附件"} · 第 ${x.source_version} 版</p>
        <small>${x.quote} · ${x.purpose}</small></details>`)}
      </details>`:null}</section>`:null}
    ${p.outstanding?.length?h`<p>补件仍须核对 · ${p.outstanding.map(k=>k==="pricing"?"核价依据":label(k)).join("、")}</p>`:null}
    ${p.outstanding?.includes("pricing")?h`<p class="in-amber">仅关联不会恢复核价。请取得较新的明确许可，在原件中逐项核实。</p>`:null}
    ${data.evidence?h`<p>核结凭据 · ${data.evidence}</p>`:null}
    <p>${name==="intake.wait"?"内部跟进说明":"办理依据"} · ${data.reason}</p><small>${p.effect||"只变更所选事项，未确认前不会生效。"}</small>
    ${review?h`<p class="in-final"><b>${invitation||(changes.length?"将勾选的新值写入 ":"只保存原件，不改登记内容 · ")+p.reference}</b> · 本次不会回复客户</p>`:null}
    <footer>${cmd("return","返回编辑")}${cmd("confirm","确认办理","","primary","check")}</footer>
  </div>`);
  if(s.recheck)pausePreview();
}

async function commit(){
  if(!staged)return;
  const proposal=staged, retry=proposal.sent;
  proposal.sent=true;
  const {name,data,key,ticket,title}=proposal;
  let result;
  try{
    result=await api("actions/"+name+"/commit",{data,key,ticket});
  }catch(error){
    if(error.status!==409||staged!==proposal||!s||name==="intake.import")throw error;
    const outcome=retry?"请先查办理记录，核实上次结果。":name==="intake.wait"?"本次未设置提醒。":"本次未办理。";
    pausePreview(outcome+error.message);
    return;
  }
  if(staged!==proposal||!s)return;
  staged=null;
  $("#sheet").close();
  let id=s.item?.id;
  if(name==="intake.import"){
    id=result.effects.find(x=>x.kind==="demand")?.object||null;
    if(id)history.replaceState({},"","/inbox/"+id);
  }
  s.mode=mobile()?"top":s.mode;
  // The in-page receipt is the success message. A second overlay obscures the next action.
  clearNotice();
  await refresh(id,{id:result.receipt,title:name==="intake.wait"?"已设工作台提醒，未发信":title});
  if(mobile())window.scrollTo(0,0);
}

export async function submit(f,submitter){
  const mode=f.dataset.inbox, key=f.dataset.key, d=s.item;
  const data=formData(f);
  const proposal={id:d?.id,version:d?.version,reason:data.reason};
  if(mode==="review"){
    const final=submitter?.value==="confirm";
    $(".in-inline",f).textContent="";
    try{
      return await preview(final?"intake.confirm":"intake.decide",decide(f,final));
    }catch(error){
      if(error.status===401||error.status===403)throw error;
      $(".in-inline",f).textContent=error.message;
      $(".in-inline",f).scrollIntoView({block:"nearest"});
      return;
    }
  }
  if(mode==="import"){
    if(data.letter.size>2000000||!data.letter.size)throw new Error("请上传小于 2 MB 的原始信件。");
    const file=await new Promise((resolve,reject)=>{
      const reader=new FileReader();
      reader.onload=()=>resolve(reader.result.split(",")[1]);reader.onerror=()=>reject(new Error("读取原信失败"));
      reader.readAsDataURL(data.letter);
    });
    return preview("intake.import",{message:file,received_at:when(data.received),reason:data.reason},f);
  }
  if(mode==="reject"){
    proposal.choices=[take(d.draft.options[Number(key)],"reject")];
    return preview("intake.decide",proposal,f);
  }
  if(mode==="copy"){
    return preview("intake.reconcile",{...proposal,document:d.materials[s.letter].document,duplicate:key==="same"},f);
  }
  if(mode==="handover"){
    if(data.to)proposal.to=Number(data.to);
    if(d.inquiry)return preview("inquiry."+(key==="offer"?"assign":key),{...proposal,id:d.inquiry,version:d.current.version},f);
    return preview("intake.transfer",{...proposal,decision:key},f);
  }
  if(mode==="delegate")return preview("intake.delegate",{until:data.until?when(data.until):null,reason:data.reason},f);
  if(mode==="takeover")return preview("intake.takeover",{id:key,version:Number(data.version),reason:data.reason},f);
  if(mode==="resolve")return preview("intake.resolve",{...proposal,evidence:data.evidence},f);
  if(mode==="wait"){
    const next=when(data.next_check);
    if(!data.next_check||Date.parse(next)<=Date.parse(s.me.at)){
      const at=f.elements.next_check;
      at.setAttribute("aria-invalid","true");
      $(".in-time-error",f).textContent="请选晚于当前上海时间 "+stamp(s.me.at,true)+" 的时间。";
      at.focus();
      return;
    }
    return preview("intake.wait",{...proposal,next_check:next},f);
  }
}

async function click(action,key){
  const d=s.item,c=s.coverage;
  switch(action){
    case "refresh":
      await refresh(d?.id,null,true);
      break;
    case "item":
      if(key===d?.id&&!s.refreshing){
        if(location.pathname!=="/inbox/"+key)history.replaceState({},"","/inbox/"+key);
        switchMode("top");
        $(".in-scroll").scrollTop=0;
        return;
      }
      if(!dirtyCheck())return;
      history.pushState({},"","/inbox/"+key);
      s.mode="top";
      await refresh(key);
      window.scrollTo(0,0);
      break;
    case "filter":
      s.filter=key;
      for(const el of document.querySelectorAll("[data-in=filter]"))el.classList.toggle("current",el.dataset.key===key);
      $("#in-list").innerHTML=queue(s);
      break;
    case "fields":
      focusPanel("draft");
      if(!d.issues.length)$("#in-edit")?.scrollIntoView({block:"start"});
      break;
    case "read":
      showLetter(Number(key),null);
      break;
    case "top":
      switchMode("top");
      $(".in-scroll").scrollTop=0;
      break;
    case "details":
      focusPanel(s.mode==="draft"?"draft":"mail");
      break;
    case "mode":
      if(["mail","draft"].includes(key)&&s.item)focusPanel(key);
      else switchMode(key);
      break;
    case "letter":
      showLetter(Number(key),null);
      break;
    case "locate":{
      const o=d.draft.options[key];
      showLetter(d.materials.findIndex(m=>m.document===o.document),o);
      break;
    }
    case "photo":{
      const image=Array.from(document.querySelectorAll(".in-mails .in-photo")).find(n=>n.dataset.path.endsWith("/"+key));
      if(!image?.src)return notify("暂未取得原图，请刷新核实。");
      modal("核对附件原图",h`<div class="in-zoom"><img alt="附件原图"></div><footer>${cmd("zoom","原始尺寸")}</footer>`);
      $(".in-zoom img").src=image.src;
      break;
    }
    case "zoom":{
      const expanded=$(".in-zoom").classList.toggle("full");
      $("#sheet [data-in=zoom]").textContent=expanded?"适应屏幕":"原始尺寸";
      break;
    }
    case "field":{
      const [id,src]=split(key);
      const same=o=>o.document===id&&o.source===src&&o.field===key&&!o.prior;
      const opt=d.draft.options.find(o=>same(o)&&o.value===$("#in-edit").elements[key].value)||d.draft.options.find(same);
      showLetter(d.materials.findIndex(m=>m.document===id),opt||{source:src});
      break;
    }
    case "excerpt":{
      const items=excerpts(d),f=$("#in-edit");
      const other=key==="cargo"?"preference":"cargo";
      modal("从原文选择"+label(key),h`<section class="in-phrases">
        <p>${key==="cargo"?"选择货物的名称。":"选择客户对运输的要求，例如是否允许中转。"}下面是邮件原话，未按用途分类。选中只填入文字和来源，请核实后再勾选。也可返回手填。</p>
        ${items.map((item,i)=>!item.pieces.length?null:h`<div>
          <b>${item.index===0?"首封":"补件 "+(item.index+1)} · 邮件正文</b>
          <p>${item.body}</p>
          ${item.pieces.map((part,j)=>f.elements[other].value.trim()===part?
            h`<details><summary>“${part}”已填作${label(other)}，也用于${label(key)}？</summary>
              ${cmd("use-excerpt",part,key+"/"+i+"/"+j)}</details>`:
            cmd("use-excerpt",part,key+"/"+i+"/"+j))}
        </div>`)}
      </section>`);
      break;
    }
    case "use-excerpt":{
      const [k,i,j]=key.split("/"), item=excerpts(d)[i];
      if(!$("#in-new").hidden)return notify("来件已经更新，请先关闭并重新核对。");
      const f=$("#in-edit"), input=f.elements[k], source=f.elements["src_"+k];
      source.value=item.document+":body";
      if(!source.value)throw new Error("原件位置已变化，请重新核对。");
      input.value=item.pieces[j];
      input.closest(".in-field").dataset.excerpt="1";
      f.elements["use_"+k].checked=false;
      changed();
      $("#sheet").close();
      const box=f.elements["use_"+k];
      box.focus({preventScroll:true});
      const panel=box.closest(".in-review");
      if(box.getBoundingClientRect().top<$(".in-panel-head",panel).getBoundingClientRect().bottom){
        box.scrollIntoView({block:"center"});
      }
      break;
    }
    case "reason":{
      const f=$("#in-edit");
      const note=noteFor(f);
      if(!note||note.length>240){
        $(".in-inline",f).textContent=note?"原件说明较长，请手动简述依据。":"请先勾选已核对的资料，再填写依据。";
        return;
      }
      if(f.elements.reason.value.trim()&&f.elements.reason.value!==f.dataset.note&&!window.confirm("用选中的原件说明替换当前核对依据吗？"))return;
      f.elements.reason.value=note;
      f.dataset.note=note;
      $(".in-inline",f).textContent="";
      f.elements.reason.dispatchEvent(new Event("input",{bubbles:true}));
      f.elements.reason.focus();
      break;
    }
    case "check-all":{
      const f=$("#in-edit");
      $(".in-inline",f).textContent="";
      const included=bulkFields(f);
      for(const k of fields){
        if(!f.elements[k].closest("details:not([open])"))f.elements["use_"+k].checked=included.includes(k);
      }
      reviewProgress();
      s.dirty=true;s.edits=(s.edits||0)+1;
      break;
    }
    case "reject":{
      if(!dirtyCheck())return;
      const row=d.draft.options[key];
      showInput("排除这份来源的数值吗？","reject",h`<p>${d.reference} · ${sourceName(d,row)} · ${label(row.field)} · ${row.quote}</p><p>其他来源不受影响。只排除这项，不退回邮件、不采用另一个数值，也不发信。确认后要取得新依据才能再用。</p>`,key);
      break;
    }
    case "copy":{
      if(!dirtyCheck())return;
      const item=d.materials[s.letter],parent=d.materials.find(x=>x.document===item.prior);
      showInput(key==="same"?"确认同一来件":"保留为新补件","copy",h`<p>${item.subject}</p>
         <p>原信 · ${parent.subject}</p><small>两份原件和办理记录都会保留。</small>`,key);
      break;
    }
    case "handover":
      if(!dirtyCheck())return;
      showInput({offer:"邀请同事接手整票",accept:"接手这票客户询价",decline:"退回这次邀请"}[key],"handover",
        key==="offer"?h`<p>${d.reference} · 对方明确接手前，仍由 ${d.owner} 负责跟进客户。</p><label>待接手人<select name="to" required>${people(s,d.recommend.id)}</select></label>`:
          h`<p>${d.reference} · ${d.owner} → ${d.pending}</p><p>${key==="accept"?"确认后由你负责，原回复期限不变。":"请写明原因和还缺什么，退回后由 "+d.owner+" 继续跟进。"}</p>`,key,key==="accept"?"接手 "+d.reference+"，按原期限跟进客户。":"");
      break;
    case "delegate":
      if(dirtyCheck())showInput("我的读信委托","delegate",key==="revoke"?h`<p>撤销后不再为你启动读信。已发出的请求可能产生费用。</p>`:
        h`<p>仅提取本人负责的普通询价来件。另须企业许可和逐件授权，不自动登记和派发。</p>
          <label>截止时间（上海时间，30 天内）<input name="until" type="datetime-local" required></label>`);
      break;
    case "unchanged":{
      const doc=d.materials.find(m=>m.status==="pending");
      if(!d.unchanged||!doc)throw Error("原件已有变化，请重新核对。");
      await preview("intake.unchanged",{id:d.id,version:d.version,document:doc.document,reason:"本人核对完整原文，仅催进度，客户要求未变。"});
      break;
    }
    case "takeover":{
      const [id,version]=key.split("/");
      if(dirtyCheck())showInput("接管本次读信","takeover",h`<p>已发出的模型请求可能计费，迟到结果不再生效。</p>
        <input type="hidden" name="version" value="${version}">`,id);
      break;
    }
    case "resolve":
      if(dirtyCheck())showInput("凭据核结","resolve",h`<label>核结凭据<input name="evidence" required maxlength="240"></label>`);
      break;
    case "question":
      modal("核对要问客户的内容",question(d));
      break;
    case "copy-question":{
      const body=$("#in-wording"),hint=$(".in-question small");
      if(!$("#in-new").hidden){hint.textContent="本票已有更新，请先核对新来件。";break;}
      try{
        await navigator.clipboard.writeText(body.textContent);
        hint.textContent="已复制草稿。未发送，也未登记。";
      }catch{
        const range=document.createRange();
        range.selectNodeContents(body);
        const selection=window.getSelection();
        selection.removeAllRanges();selection.addRange(range);
        hint.textContent="请手动复制选中的内容。未发送。";
      }
      break;
    }
    case "wait":{
      const at=s.me.at, previous=d.schedule?.follow_at;
      const when=suggestedTime(at,15,d.due_at);
      if(dirtyCheck())showInput(key==="ask"?"核对询问内容和提醒时间":previous?"调整跟进时间":"设置跟进提醒","wait",h`
        ${key==="ask"?question(d):null}
        <p>${d.reference} · 由 ${d.owner} 跟进。确认后只在工作台提醒，不发信、不登记。</p>
        ${previous?h`<p>原定跟进 · ${stamp(previous,true)}</p>`:null}
        <label>什么时候提醒跟进（上海时间）<input name="next_check" type="datetime-local" value="${when}" aria-describedby="in-time-error" required></label>
        <div id="in-time-error" class="in-time-error" role="alert"></div>
        <small>可调整。${d.purpose==="inquiry"?"回复客户":"办理"}期限 ${stamp(d.due_at,true)} 不变。</small>`,"",followUp(d));
      break;
    }
    case "import":
      if(dirtyCheck())showInput("补入原始来件","import",h`<p>仅限本次虚构材料，补入不改变邮箱清单。</p>
        <label>原始邮件<input type="file" name="letter" accept=".eml,message/rfc822" required></label>
        <label>原始到件（上海时间）<input type="datetime-local" step="1" name="received" required></label>`);
      break;
    case "coverage":
      modal("收件情况",h`<div class="in-preview">${mailWarning(c)}<p>${c.problem||"按当前邮箱清单核对。人工补入单列，原件按指纹核重。"}</p>
        ${facts([["原邮箱已取",c.received+" / "+(c.total??"未知")],["人工补入",c.manual],["取得记录",c.arrivals],["缺件编号",c.gaps.join("、")||"暂无已知缺口"],
          ["上次清点",stamp(c.observed_at,true)],["最近完整",stamp(c.last_complete,true)],["值班",c.duty],["渠道",c.enabled?"只读":"已停用"],["模型委托",c.model?"按授权原件处理":"已关闭"]])}
        <small>${c.folder} · ${c.epoch||"待清点"} · 授权版本 ${c.version}</small></div>`);
      break;
    case "history":modal("核对与交接记录",log(s));break;
    case "recheck":
      $("#sheet").close();
      await refresh(d?.id,null,true);
      break;
    case "confirm":await commit();break;
    case "return":{
      const back=staged?.back;
      staged=null;
      if(back){modal("返回核对",h`<div id="in-back"></div>`);$("#in-back").replaceWith(back);}
      else $("#sheet").close();
      break;
    }
    case "cancel":$("#sheet").close();staged=null;break;
  }
}

document.addEventListener("click",async e=>{
  const btn=e.target.closest("button[data-in]");
  if(!btn||!s||btn.disabled)return;
  btn.disabled=true;
  try{await click(btn.dataset.in,btn.dataset.key);}
  catch(error){s?.fail(error);}
  finally{btn.disabled=false;}
});
function changed(){
  s.edits=(s.edits||0)+1;
  s.dirty=true;
  reviewProgress();
}
document.addEventListener("input",e=>{
  if(!s)return;
  if(e.target.name==="next_check"&&e.target.closest(".in-form")){
    e.target.removeAttribute("aria-invalid");
    $(".in-time-error").textContent="";
  }
  if(e.target.id==="in-search"){
    s.term=e.target.value;
    $("#in-list").innerHTML=queue(s);
  }else if(e.target.closest("#in-edit")){
    const row=e.target.closest(".in-field");
    if(row&&e.target.type!=="checkbox")$(".in-check input",row).checked=Boolean($(".in-value input",row).value.trim());
    changed();
  }
});
document.addEventListener("visibilitychange",()=>{
  if(!document.hidden&&s)poll().catch(error=>s?.fail(error));
});

export function current(){
  return s;
}

export function locateOriginal(view){
  const root=$("#work");
  if(!root||root.dataset.item!==view.id||Number(root.dataset.version)!==view.version||
    s?.dirty||s?.refreshing||$("#sheet").open||document.hidden||!$("#in-new").hidden)return null;
  const targets=view.anchors.map(({document,source})=>{
    const index=s.item.materials.findIndex(m=>m.document===document&&!m.sealed&&m.intact);
    const loc=s.item.materials[index]?.locations.find(x=>x.key===source);
    return {index,loc};
  });
  if(!targets.length||targets.some(t=>!t.loc?.text))return null;
  const observed=[];
  for(const index of new Set(targets.map(t=>t.index))){
    const group=targets.filter(t=>t.index===index);
    showLetter(index,null);
    for(const t of group){
      const node=document.getElementById("loc-"+t.loc.key);
      if(!node?.getClientRects().length||!node.textContent.includes(t.loc.text))return null;
      node.classList.add("primary-source");
      if(t===group[0])node.scrollIntoView({block:"center"});
      observed[targets.indexOf(t)]={document:s.item.materials[s.letter].document,source:node.id.slice(4)};
    }
  }
  return {id:root.dataset.item,version:Number(root.dataset.version),anchors:observed,editor:String(s.edits||0)};
}
