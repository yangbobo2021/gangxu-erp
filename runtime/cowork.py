# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Use authorized projections only. No UI report is a command or an approval."""

import hashlib
import json
from typing import Literal
from uuid import UUID

from pydantic import Field

from core import queue
from core.contracts import Input, Text, SHANGHAI, allowed, found, iso, require
from . import buying, discovery, inbox, presentation as screen
from modules.mailroom.api import mailbox
from modules.pricing import api as pricing


class Desk(Input):
    inquiry: UUID


class Request(Desk):
    revision: int = Field(ge=0, strict=True)
    basis: str = Field(min_length=64, max_length=64)


class Ask(Request):
    intent: Literal["plan"]
    question: Text
    key: Text
    tab: screen.Tab
    window: UUID | None = None


class Update(Request):
    view: screen.View


class Landing(Input):
    id: UUID
    observed: screen.View
    window: UUID | None = None


def snapshot(a, uid, *, prices=buying.priced):
    def read(topic, obj=uid):
        return discovery.query(a, {"topic": topic, "object": obj})["rows"]

    fields = {}
    tabs = ["summary", "history", "sources"]
    if a.role not in discovery.TOPICS["compare"].roles:
        q = found(next(iter(read("inquiry")), None))
        docs = read("mail")
        rates, drafts = [], []
    else:
        tabs += ["compare", "drafts"]
        q, docs, rates, drafts = discovery.quote_snapshot(a, uid, prices)
        fields = {
            k: f.label
            for k, f in discovery.fields(a, discovery.visible(a, "compare")).items()
            if k
            not in {
                "binding",
                "sha",
                "link",
                "link_version",
                "choice_version",
                "check_version",
                "terms",
                "transfer_sources",
                "reply_revision",
                "subject",
            }
        }
    today = a.at.astimezone(SHANGHAI).date().isoformat()
    due = sorted(
        [
            {"reference": r["reference"], "owner": r["owner"], "time": r["promise_due"] or r["due_at"]}
            for r in read("inquiry", None)
            if a.id in (r["owner_id"], r["pending_id"])
            and (r["promise_due"] or r["due_at"])[:10] <= today
        ],
        key=lambda v: v["time"],
    )
    # Do not hash wall-clock seconds. Timed eligibility and pending items are factual results.
    facts = {
        "q": q,
        "docs": docs,
        "rates": rates,
        "drafts": drafts,
        "fields": fields,
        "due": due,
        "tabs": tabs,
        "day": today,
    }
    if a.authority != 1:
        facts["authority"] = a.authority
    if mailbox.configured(a):
        facts["channel"] = mailbox.box(a).version
        pending = [h["link"] for h in q["holds"] if h.get("intake")]
        if len(pending) == 1 and a.role in discovery.TOPICS["intake"].roles:
            if demand := inbox.related(a, uid):
                (item,) = read("intake", demand)
                if original := inbox.pending_origin(item, q, pending[0]):
                    facts["pending"] = original
    fingerprint = hashlib.sha256(
        json.dumps(facts, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return facts, fingerprint


def _edit_ref(facts, link):
    # This can identify an unchanged offer for comparison, never authorize a save.
    rate = next((r for r in facts["rates"] if r["link"] == link and r["checked"]), None)
    if not rate:
        return None
    latest = next((d for d in facts["drafts"] if d["link"] == link), None)
    return {
        "authority": facts.get("authority", 1),
        "channel": facts.get("channel"),
        "binding": rate["binding"],
        "check": rate["check_version"],
        "draft": [latest["id"], latest["version"]] if latest else None,
    }


def _stored_view(a, facts, basis, view, *, human):
    w, q = view.get("working"), facts["q"]
    if not w or a.id != q["owner_id"]:
        return view
    # Navigation can carry an existing input through either path. Keep its origin.
    old = queue.desk(a, q["id"])
    if old and old.basis == basis and old.view.get("working") == w:
        ref = old.view.get("_manual")
    else:
        ref = _edit_ref(facts, w["link"]) if human else None
    return view | {"_manual": ref} if ref else view


def state(a, uid, basis, *, seller_facts=None):
    desk = queue.desk(a, uid)
    stale = bool(desk and desk.basis != basis)
    view = dict(desk.view) if desk else {}
    ref = view.pop("_manual", None)
    result = {
        "basis": basis,
        "revision": desk.revision if desk else 0,
        "stale": stale,
        "view": view if desk and not stale else None,
    }
    # Only the seller's decision page may compare a previous human input.
    if stale and seller_facts and ref and (w := view.get("working")):
        if ref == _edit_ref(seller_facts, w["link"]):
            result["prior_edit"] = w
    return result


def history(a, uid, basis):
    jobs = queue.mine(a).filter(inquiry=uid, intent="plan").order_by("-created")[:12]
    records = []
    for job in jobs:
        current = job.scope.get("basis") == basis and job.scope.get("authority") == a.authority
        result = {
            "id": str(job.id),
            "question": job.request["question"],
            "created": iso(job.created),
            "state": job.state if current else "stale",
            "detail": job.detail if current else "依据已变化，请重新核对。",
            "landing": job.landing if current else None,
            "invocation": queue.stats(job),
        }
        if current and job.state == "ready":
            result["result"] = job.result
        records.append(result)
    return records[::-1]


def resume(a, body):
    uid = Desk.model_validate(body).inquiry
    _, basis = snapshot(a, uid)
    return state(a, uid, basis) | {"records": history(a, uid, basis)}


def sync(a, body):
    p = Update.model_validate(body)
    facts, basis = snapshot(a, p.inquiry)
    require(p.basis == basis)
    view = screen.validate(a, facts, p.view.model_dump(mode="json"))
    stored = _stored_view(a, facts, basis, view, human=True)
    revision = queue.save_desk(a, p.inquiry, p.revision, basis, stored)
    result = {"basis": basis, "revision": revision, "view": view}
    if w := view.get("working"):
        r = found(next((r for r in facts["rates"] if r["link"] == w["link"]), None))
        previous = next((d for d in facts["drafts"] if d["link"] == w["link"]), None)
        result["trial"] = pricing.trial(r["cost"], w["sale"], previous)
    return result


def context(a, req, *, validate=True):
    uid = req["inquiry"]
    facts, basis = snapshot(a, uid)
    q = facts["q"]
    desk = state(a, uid, basis)
    if validate:
        require(
            req["revision"] == desk["revision"] and req["basis"] == basis,
            "业务或手工编辑已变化，请刷新后继续。",
        )
    allowed(req["tab"] in facts["tabs"])
    scope = {
        "actor": a.id,
        "team": a.team,
        "role": a.role,
        "owner": q["owner_id"],
        "version": q["version"],
        "inquiry": q["id"],
        "basis": basis,
        "revision": req["revision"],
    }
    if req.get("window"):
        scope["window"] = req["window"]
    view = desk["view"] or {}
    working = None
    if edit := view.get("working"):
        option = found(next((r for r in facts["rates"] if r["link"] == edit["link"]), None))
        working = {"code": option["code"], "sale": edit["sale"], "valid_before": edit["valid_before"]}
    previous = [r["question"] for r in history(a, uid, basis) if r["landing"]][-3:]
    data = {
        "operator": a.name,
        "role": a.role,
        "time": iso(a.at),
        "timezone": "Asia/Shanghai",
        "inquiry": {
            k: q[k]
            for k in (
                "reference",
                "route",
                "service",
                "gross_kg",
                "transfer_policy",
                "owner",
                "promise_due",
                "due_at",
                "version",
            )
        },
        "tabs": facts["tabs"],
        "tab": req["tab"],
        "fields": facts["fields"],
        "offers": [{k: r[k] for k in facts["fields"]} for r in facts["rates"]],
        "aliases": screen.aliases(facts["rates"]),
        "previous": previous,
        "working": working,
        "question": req["question"],
        "parts": screen.question_parts(req["question"]),
        "focus": [r["code"] for r in facts["rates"] if r["link"] == view.get("link")],
        "can_prefill": screen.can_edit(a, q),
    }
    can_filter = bool(screen.filter_evidence(data["parts"]))
    if not can_filter and (members := screen.displayed(req["tab"], view)):
        data["displayed"] = members
    skill = screen.skill(
        editable=data["can_prefill"], can_filter=can_filter, can_follow="displayed" in data
    )
    return scope, skill, data


def formulate(a, job, plan):
    facts, basis = snapshot(a, job.inquiry)
    current = state(a, job.inquiry, basis)
    require(basis == job.scope["basis"] and current["revision"] == job.scope["revision"])
    return screen.decide(a, facts, job.request, plan, current["view"])


def land(a, body):
    p = Landing.model_validate(body)
    job = queue.get(a, p.id)
    require(job.state == "ready" and job.intent == "plan")
    queue.live_view(job, p.window)
    facts, basis = snapshot(a, job.inquiry)
    require(job.scope.get("basis") == basis and job.scope.get("authority") == a.authority)
    view = screen.validate(a, facts, p.observed.model_dump(mode="json"))
    require(view == job.result["view"], "实际页面与提议不一致，请手工核对。")
    if job.landing:
        return job.landing
    stored = _stored_view(a, facts, basis, view, human=False)
    revision = queue.save_desk(a, job.inquiry, job.scope["revision"], basis, stored)
    return queue.mark(
        job,
        {
            "revision": revision,
            "basis": basis,
            "at": iso(a.at),
            "tab": view["tab"],
            "inquiry": str(job.inquiry),
            "effect": "view_only",
            **{key: view[key] for key in ("draft", "fragment", "origin") if view.get(key)},
        },
    )
