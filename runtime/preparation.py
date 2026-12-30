# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Private, revocable work preparation. Reuse Run, the signed action bus and the original receipts."""

import hashlib
import json
from datetime import timedelta
from uuid import UUID
from django.utils import timezone

from core import mandates, queue
from core.contracts import COST, Input, Problem, Text, allowed, found, require, iso
from modules.mailroom import api as mail
from modules.procurement.api import helpdesk, reviews, office
from . import buying, discovery, presentation, prep_tools, sources


class Ask(Input):
    key: Text
    inquiry: UUID
    question: Text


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
    r = reviews.records(a).filter(inquiry=uid).last()
    h = helpdesk.active(a).filter(inquiry=uid).first() or next(
        iter(helpdesk.latest(a, uid).values()), None
    )
    allowed(
        a.id == q["owner_id"]
        or (r and r.reviewer_id == a.id)
        or (h and h.job.owner_id == a.id and h.job.state in ("accepted", "done") and not r)
    )
    method = office.suggestions(a, q)
    names = presentation.offer_names(rates)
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
            drafts,
            helpdesk.snapshot(h) if h else None,
            reviews.snapshot(r) if r else None,
            [bool(t and t.job.due_at <= a.at) for t in (h, r)],
            desk.revision if desk else 0,
        ]
    )
    return scope, view, q, method, rates


def group(a, job):
    allowed(job.intent == "prepare" and job.actor_id == a.id)
    return list(
        queue.mine(a).filter(intent="prepare", scope__round=job.scope["round"]).order_by("created", "id")
    )


def start(a, body, *, trigger=None):
    data = Ask.model_validate(body).model_dump(mode="json")
    require(len(data["key"]) <= 100)
    stamp, *_ = situation(a, data["inquiry"])
    if trigger:
        allowed(authorized(a)["person"]["automatic"])
    cycle = digest([stamp, data["question"], trigger])
    request = data | dict(intent="prepare", trigger=trigger)
    pool = queue.mine(a).filter(intent="prepare", inquiry=data["inquiry"])
    # A duplicate on either device refers to the whole preparation, including a stopped or unknown call.
    existing = pool.filter(scope__round=cycle, scope__step=0).first()
    if existing:
        return progress(a, dict(id=str(existing.pk)))
    require(
        not pool.filter(state__in=["unknown", "stopping"]).exists(), "上次调用尚未核清，先手工办理。"
    )
    scope = dict(round=cycle, stamp=stamp, step=0)
    job = queue.enqueue(a, request, cycle, scope)
    return dict(id=str(job.pk), state=job.state, detail=job.detail)


def inspect(a, job):
    """Same live check at tool read, egress, return, redisplay and confirmation."""
    stamp, view, q, method, rates = situation(a, str(job.inquiry))
    require(stamp == job.scope["stamp"] and job.role == a.role, "本票或个人工作条件已经变化。")
    if job.request.get("trigger"):
        allowed(authorized(a)["person"]["automatic"])
    message = dict(question=job.request["question"], **view)
    if job.scope["step"]:
        readings = fetch(a, q["id"], job.scope["sources"])
        require(digest(readings) == job.scope["proof"], "原依据已变化。")
        message.pop("sources")
        message["findings"] = [{k: v for k, v in f.items() if k != "origins"} for f in readings]
    return message, q, method, rates


def check(a, job):
    require(job.intent == "prepare" and job.actor_id == a.id)
    require(timezone.now() < group(a, job)[0].created + timedelta(minutes=5), "准备超时，已停止。")
    return prep_tools.skill(job.scope["step"]), inspect(a, job)[0]


def fetch(a, uid, keys):
    require(0 < len(keys) <= 2 and len(set(keys)) == len(keys))
    return [
        discovery.query(a, dict(topic="evidence", object=uid, where={"source": key}))["rows"][0]
        for key in keys
    ]


def next_step(a, job, direction, q):
    readings = fetch(a, q["id"], direction.sources)
    proof = digest(readings)
    second = job.scope | dict(step=1, sources=direction.sources, proof=proof, codes=direction.codes)
    require(len(group(a, job)) == 1 and not job.scope["step"])
    queue.enqueue(a, job.request | dict(key="proof-" + job.scope["round"]), digest(second), second)
    queue.finish(job, "ready", "已核对原件或业务记录，正在整理依据。", dict(readings=readings))


def conclude(a, job, decision, q, rates):
    results = fetch(a, q["id"], job.scope["sources"])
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
    if focus:
        r = found(next((r for r in rates if r["code"] == focus), None))
        if r["eligible"] and r["checked"]:
            text = f"请重点核对 {focus}，已核成本 USD {r['cost']} / 票，预计 {r['days']} 天。" + text
        else:
            text = f"请先核对 {focus} 的适用条件。" + text
    return dict(
        kind="evidence",
        state=state,
        focus=focus,
        text=text,
        readings=ordered,
        owner=q["owner"],
        reference=q["reference"],
    )


def direction(a, job, p, q, method, rates):
    links = {r["code"]: r["link"] for r in rates}
    require(len(p.codes) == len(set(p.codes)) and set(p.codes) <= links.keys())
    ids = [links[k] for k in p.codes]
    if p.intent == "inspect":
        next_step(a, job, p, q)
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
    require(len(person) == 1 and p.person in job.request["question"], "请核对同名或未指定的同事。")
    to = person[0]["id"]
    if p.intent == "remember":
        require(p.span and p.span in job.request["question"] and not ids)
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
    return dict(
        kind="request",
        to=to,
        targets=ids,
        person=p.person,
        text=f"仅本次请{p.person}核对{where}，请核实范围、内容和交回时间。",
        reference=q["reference"],
    )


def accept(a, job, p):
    _, q, method, rates = inspect(a, job)
    result = (
        conclude(a, job, p, q, rates) if job.scope["step"] else direction(a, job, p, q, method, rates)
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
    if tail.state not in ("ready", "queued", "running"):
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
