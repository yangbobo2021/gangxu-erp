# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Private, revocable work preparation. Reuse Run, the signed action bus and the original receipts."""

import hashlib
import json
from datetime import timedelta
from uuid import UUID
from django.utils import timezone

from core import access, mandates, queue
from core.contracts import COST, Input, Problem, Text, allowed, require, iso
from modules.mailroom import api as mail
from modules.inquiry import api as inquiry
from modules.procurement.api import helpdesk, reviews, office, facts
from . import buying, discovery, presentation, prep_tools, sources


class Ask(Input):
    key: Text
    inquiry: UUID
    question: Text


class Resume(Input):
    inquiry: UUID


class Poll(Input):
    id: UUID


def digest(data):
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, default=str, ensure_ascii=False).encode()
    ).hexdigest()


def authorized(a):
    if a.role not in COST or not mail.mailbox.configured(a):
        return {}
    office_box = mail.mailbox.box(a)
    grant = mandates.work(a)
    if office_box.model and office_box.enabled and grant:
        return dict(person=grant, office=office_box.version)
    return {}


def situation(a, uid):
    """Keep costs, original text and findings out of the initial model message."""
    grant = authorized(a)
    allowed(grant)
    q, docs, rates, drafts = buying.priced(a, uid)
    r = reviews.active(a).filter(inquiry=uid).first()
    h = helpdesk.active(a).filter(inquiry=uid).first() or next(
        iter(helpdesk.latest(a, uid).values()), None
    )
    allowed(
        a.id == q["owner_id"]
        or (
            r
            and r.reviewer_id == a.id
            and r.job.state == "accepted"
            and r.job.due_at > a.at
            and reviews.authorized(a, r)
        )
        or (
            h
            and h.job.owner_id == a.id
            and not r
            and h.basis == q["basis"]
            and (h.job.state == "done" or (h.job.state == "accepted" and h.job.due_at > a.at))
        )
    )
    method = office.suggestions(a, q)
    names = presentation.offer_names(rates)
    if h and h.job.owner_id == a.id and not r and q["owner_id"] != a.id:
        helpdesk.qualification(a, h)
        allowed(
            h.scope.get("worker_version") == a.authority
            and h.scope.get("boundary") == mail.approval_revision(a)
        )
        rates = helpdesk.bounded(h, rates)
    desk = queue.desk(a, uid)
    catalog = sources.catalog(a)
    chosen = {
        k: q[k]
        for k in (
            "reference",
            "customer",
            "route",
            "cargo",
            "service",
            "gross_kg",
            "boxes",
            "volume_cbm",
            "owner",
            "preference",
        )
    }
    view = dict(
        me=a.name,
        role=a.role,
        day=iso(a.at)[:10],
        inquiry=chosen,
        quotes=[dict(code=x["code"], label=names[x["link"]]["label"]) for x in rates],
        people=[x["name"] for x in method["people"]] if method else [],
        sources=catalog,
    )
    scope = digest(
        [
            a.team,
            a.id,
            a.authority,
            grant,
            q,
            view,
            method,
            mail.approval_revision(a),
            [[d["id"], d["version"], d["sha"]] for d in docs],
            rates,
            helpdesk.snapshot(h) if h else None,
            reviews.snapshot(r) if r else None,
            [bool(t and t.job.due_at <= a.at) for t in (h, r)],
        ]
    )
    editing = digest([drafts, desk.revision if desk else 0])
    return scope, view, q, method, rates, editing


def group(a, job):
    allowed(job.intent == "prepare" and job.actor_id == a.id)
    return list(
        queue.mine(a).filter(intent="prepare", scope__round=job.scope["round"]).order_by("created", "id")
    )


def start(a, body, *, trigger=None):
    data = Ask.model_validate(body).model_dump(mode="json")
    require(len(data["key"]) <= 100)
    stamp, *_, editing = situation(a, data["inquiry"])
    if trigger:
        allowed(authorized(a)["person"]["automatic"])
    cycle = digest([stamp, data["question"], trigger, None if trigger else editing])
    request = data | dict(intent="prepare", trigger=trigger)
    pool = queue.mine(a).filter(intent="prepare", inquiry=data["inquiry"])
    # A duplicate on either device refers to the whole preparation, including a stopped or unknown call.
    existing = pool.filter(scope__round=cycle, scope__step=0).first()
    if existing:
        return progress(a, dict(id=str(existing.pk)))
    require(
        not pool.filter(state__in=["unknown", "stopping"]).exists(), "上次调用尚未核清，先手工办理。"
    )
    scope = dict(round=cycle, stamp=stamp, editing=editing, step=0)
    job = queue.enqueue(a, request, cycle, scope)
    return dict(id=str(job.pk), state=job.state, detail=job.detail)


def inspect(a, job):
    """Same live check at tool read, egress, return, redisplay and confirmation."""
    stamp, view, q, method, rates, editing = situation(a, str(job.inquiry))
    if job.state in {"queued", "running"}:
        require(editing == job.scope.get("editing"), "你已自行修改，这次准备停止。")
    require(stamp == job.scope["stamp"] and job.role == a.role, "本票或个人工作条件已经变化。")
    if job.request.get("trigger"):
        allowed(authorized(a)["person"]["automatic"])
    message = dict(question=job.request["question"], **view)
    if job.scope["step"]:
        require("offers" in job.scope, "旧准备没有可核对的取证范围，请重新准备。")
        readings = fetch(a, q["id"], job.scope["sources"], job.scope["offers"])
        require(digest(readings) == job.scope["proof"], "原依据已变化。")
        message.pop("sources")
        message["findings"] = [{k: v for k, v in f.items() if k != "origins"} for f in readings]
    return message, q, method, rates


def check(a, job):
    require(job.intent == "prepare" and job.actor_id == a.id)
    require(timezone.now() < group(a, job)[0].created + timedelta(minutes=5), "准备超时，已停止。")
    return prep_tools.skill(job.scope["step"]), inspect(a, job)[0]


def fetch(a, uid, keys, targets):
    require(0 < len(keys) <= 2 and len(set(keys)) == len(keys))
    return [
        discovery.query(
            a, dict(topic="evidence", object=uid, where={"source": key}, targets=targets or None)
        )["rows"][0]
        for key in keys
    ]


def next_step(a, job, direction, q, named):
    # A named subset remains a subset even when the model chooses investigation before delegation.
    targets = [r["link"] for r in named]
    readings = fetch(a, q["id"], direction.sources, targets)
    proof = digest(readings)
    second = job.scope | dict(
        step=1,
        sources=direction.sources,
        proof=proof,
        offers=targets,
        codes=[r["code"] for r in named] or direction.codes,
    )
    second["person"] = direction.person
    require(len(group(a, job)) == 1 and not job.scope["step"])
    queue.enqueue(a, job.request | dict(key="proof-" + job.scope["round"]), digest(second), second)
    queue.finish(job, "ready", "已核对原件或业务记录，正在整理依据。", dict(readings=readings))


def conclude(a, job, decision, q, rates, method):
    results = fetch(a, q["id"], job.scope["sources"], job.scope["offers"])
    by_key = {f["source"]: f for f in results}
    require(sorted(decision.citations) == sorted(by_key))
    state = max((f["state"] for f in results), key=("verified", "gap", "unknown").index)
    require(state == decision.conclusion, "结论与来源不一致。")
    focus = decision.focus
    if focus:
        require(
            any(r["code"] == focus for r in rates)
            and (not job.scope["codes"] or focus in job.scope["codes"])
        )
    ordered = [by_key[k] for k in decision.citations]
    text = " ".join(f["summary"] for f in ordered)
    require(focus or not decision.alternative)
    if focus:
        text = facts.explain(focus, decision.alternative, ordered) + text
    targets = job.scope["offers"]
    if targets:
        require(not decision.alternative or decision.alternative in job.scope["codes"])
        text = "本次只核对 " + "、".join(job.scope["codes"]) + "。" + text
    addressee = job.scope.get("person")
    person = [x for x in (method or {}).get("people", []) if x["name"] == addressee]
    recipient = person[0] if len(person) == 1 and addressee in job.request["question"] else {}
    return dict(
        kind="evidence",
        targets=targets,
        to=recipient.get("id"),
        person=recipient.get("name"),
        state=state,
        focus=focus,
        alternative=decision.alternative,
        text=text,
        readings=ordered,
        owner=q["owner"],
        reference=q["reference"],
    )


def direction(a, job, p, q, method, rates):
    links = {r["code"]: r["link"] for r in rates}
    require(len(p.codes) == len(set(p.codes)) and set(p.codes) <= links.keys())
    ids = [links[k] for k in p.codes]
    if p.intent in {"request", "filter"}:
        mentioned = {r["code"] for r in presentation.named_rates(job.request["question"], rates)}
        require(mentioned == set(p.codes), "请核对本次指定的回价。")
    if p.intent == "inspect":
        named = presentation.named_rates(job.request["question"], rates)
        require(not named or set(p.codes) <= {r["code"] for r in named})
        next_step(a, job, p, q, named)
        return None
    require(not p.sources)
    if p.intent == "filter":
        require(ids)
        return dict(kind="filter", links=ids, text="只查看 " + "、".join(p.codes) + "，不缩小委托范围。")
    if p.intent in ("private", "clarify"):
        return dict(
            kind=p.intent,
            text="仅保留本人准备，未转交。"
            if p.intent == "private"
            else "需要你核实办理意图和对象，尚未转交。",
        )
    require(method and not q["holds"] and not q["pending_id"])
    person = [x for x in method["people"] if x["name"] == p.person]
    if p.person or p.intent == "remember":
        require(len(person) == 1 and p.person in job.request["question"], "请核对同名或未指定的同事。")
    to = person[0]["id"] if person else None
    if p.intent == "remember":
        require(
            p.span
            and p.span in job.request["question"]
            and not ids
            and not any(c.isdecimal() for c in job.request["question"]),
            "暂不自动解释额外数字条件，请手工限定范围。",
        )
        sample = method.get("example")
        result = dict(
            kind="remember",
            text=f"{q['customer']}普通空运出口优先请{p.person}核价。换客户、禁止中转、资料未核或不在岗时不套用。",
            to=to,
            span=p.span,
        )
        if not sample or sample["to"] != to or method["full_price"]:
            result["text"] += " 须先有本人自由选择且已交回的同类经历，暂不能保存。"
            return result
        data = dict(
            id=sample["id"],
            version=sample["version"],
            revision=(method["saved"] or {}).get("version", 0),
            choice="keep",
            reason="本人确认普通空运出口的分工建议",
        )
        buying.remember(a, office.Remember.model_validate(data))
        return result | dict(action="buy.method", data=data)
    require(p.intent == "request")
    where = "、".join(p.codes) if ids else "本票全部适用回价"
    possible = (
        not helpdesk.active(a).filter(inquiry=q["id"]).exists()
        and helpdesk.needs_help(a, q, rates)
        and all(r["eligible"] or r["transfer_pending"] for r in rates if r["link"] in ids)
    )
    message = f"仅本次请{p.person or '你选定的同事'}核对{where}。"
    if not possible:
        message += "当前已有办理结果、正在办理或所选回价不适用，不能直接再交办。"
    elif not to:
        message += "请你选择接收人和交回时间。"
    return dict(
        kind="request",
        to=to,
        targets=ids,
        person=p.person,
        text=message,
        available=possible,
        reference=q["reference"],
    )


def accept(a, job, p):
    _, q, method, rates = inspect(a, job)
    result = (
        conclude(a, job, p, q, rates, method)
        if job.scope["step"]
        else direction(a, job, p, q, method, rates)
    )
    if result:
        queue.finish(job, "ready", "已准备，待本人核对。未办理正式业务。", result)


def progress(a, body):
    job = queue.get(a, Poll.model_validate(body).id)
    steps = group(a, job)
    tail = steps[-1]
    records = [dict(id=str(r.pk), state=r.state, detail=r.detail, usage=queue.stats(r)) for r in steps]
    result = dict(
        id=str(steps[0].pk),
        state=tail.state,
        detail=tail.detail,
        steps=records,
        tokens=sum((r["usage"] or {}).get("tokens") or 0 for r in records),
    )
    if tail.landing:
        return result | dict(
            state="confirmed", detail="本人已确认，可回查办理记录。", landing=tail.landing
        )
    if tail.state not in ("ready", "queued", "running"):
        if tail.scope["step"] and tail.state in {"failed", "unknown"}:
            try:
                _, q, *_ = inspect(a, tail)
                result["checked"] = fetch(a, q["id"], tail.scope["sources"], tail.scope["offers"])
            except Problem:
                pass
        return result
    try:
        inspect(a, tail)
    except Problem:
        return result | dict(state="stale", detail="权限、人工编辑或依据已变，请按当前资料重核。")
    result["question"] = tail.request["question"]
    if tail.state == "ready":
        result["result"] = tail.result
        result["landing"] = tail.landing
    return result


def stop(a, body):
    pk = Poll.model_validate(body).id
    for job in group(a, queue.get(a, pk)):
        if job.state in ("running", "queued"):
            queue.cancel(a, job.pk)
    return progress(a, body)


def latest(a, body):
    uid = Resume.model_validate(body).inquiry
    item = (
        queue.mine(a).filter(intent="prepare", inquiry=uid, scope__step=0).order_by("-created").first()
    )
    return progress(a, dict(id=item.pk)) if item else {}


def for_action(a, pk, name, payload):
    """Bind a proposal only to its precise effect. Changed choices take the manual preview route."""
    job = group(a, queue.get(a, pk))[-1]
    require(job.state == "ready" and not job.landing, "请核查是否已经确认。")
    inspect(a, job)
    result = job.result
    if result.get("action") == "buy.method" and name == "buy.method":
        expected = office.Remember.model_validate(result["data"])
        require(expected == payload, "办理方法已改，请按本人修改后的内容单独预览。")
    elif result.get("kind") == "request" and name == "buy.request":
        require(
            result["available"]
            and payload.id == job.inquiry
            and (result["to"] is None or result["to"] == payload.to)
            and sorted(map(str, payload.targets or [])) == sorted(result["targets"])
        )
    elif result.get("kind") == "evidence" and name in {"buy.request", "buy.respond", "draft.submit"}:
        require(payload.reason == result["text"], "说明已经修改，请按本人编辑的内容单独预览。")
        if name == "buy.request":
            require(payload.id == job.inquiry and (not result["to"] or payload.to == result["to"]))
            require(
                sorted(map(str, payload.targets or [])) == sorted(result["targets"]),
                "请核对原委托范围。",
            )
        elif name == "buy.respond":
            h = helpdesk.one(a, payload.id)
            require(h.inquiry == job.inquiry and payload.decision == "return")
            if result["targets"]:
                require(
                    set(h.scope["links"]) == set(result["targets"]), "局部说明不能代表本次整份交回。"
                )
        else:
            require(
                payload.id == job.inquiry and result.get("focus") and result.get("state") == "verified"
            )
            require(
                any(
                    r["link"] == str(payload.link) and r["code"] == result["focus"]
                    for r in buying.rows(a, job.inquiry)
                )
            )
    else:
        raise Problem("这份准备不支持该操作，请先核实当前事项。")
    return job


def applied(a, job, receipt):
    proof = access.proof(a, receipt["kind"], receipt["object"], receipt["version"])
    require(proof["actor"] == a.id and proof["receipt"] == receipt["receipt"])
    queue.mark(job, {k: receipt[k] for k in ("receipt", "action", "at", "kind", "object", "version")})


CHECK_BACK = (
    "请按客户偏好比较这次交回的可用方案、成本和时效，选一份值得优先考虑的方案，准备简短的内部送选说明。"
)
CHECK_EVIDENCE = "请核实这次委托相关的回价和补充依据，准备简短的内部交回说明。"
REASSESS = "请按最新客户条件核实原有回价还有哪些可用，准备需要重新核价的要点。"


def react(a, receipt):
    """Only committed, non-trivial events. Enqueue under the recipient, never the sender."""
    if receipt["action"] not in {"buy.respond", "inquiry.accept", "intake.confirm"}:
        return
    try:
        if receipt["action"] == "buy.respond":
            h = helpdesk.one(a, receipt["object"])
            if h.job.version != receipt["version"] or h.job.state not in {"accepted", "done"}:
                return
            q = inquiry.read(a, h.inquiry)
            if h.basis != q["basis"]:
                return
            if h.job.state == "accepted":
                who, question = h.job.owner_id, CHECK_EVIDENCE
            else:
                if h.scope.get("recipient_id") != q["owner_id"]:
                    return
                who, question = q["owner_id"], CHECK_BACK
        else:
            # A supplement first binds the document, then revises and checks the same inquiry.
            revisions = [e for e in receipt["effects"] if e["kind"] == "inquiry"]
            if len({e["object"] for e in revisions}) != 1:
                return
            q = inquiry.read(a, revisions[-1]["object"])
            if q["version"] != max(e["version"] for e in revisions):
                return
            who, question = q["owner_id"], REASSESS
        if q["holds"] or q["pending_id"]:
            return
        m = (
            access.active(a.team)
            .select_related("user")
            .filter(pk=who, prepare_mandate__automatic=True)
            .first()
        )
        if not m:
            return
        with access.principal(m.user) as recipient:
            if not authorized(recipient) or not buying.rows(recipient, q["id"]):
                return
            start(
                recipient,
                dict(inquiry=q["id"], question=question, key="auto-" + receipt["receipt"]),
                trigger=receipt["receipt"],
            )
    except Problem:
        # The signed business record and its manual work item remain the source of truth.
        return
