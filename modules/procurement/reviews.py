# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""A named invitation for one verified draft. No personal workspace is handed over."""

from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

from django.conf import settings
from django.db.models import Q

from core import access, jobs
from core.work import Bounds
from core.contracts import (
    Change,
    Edit,
    FOLLOW,
    PROCURE,
    SELL,
    Plan,
    Version,
    When,
    allowed,
    found,
    iso,
    require,
)
from . import helpdesk, office
from .models import DraftReview


class Submit(Edit):
    link: UUID
    draft: UUID
    draft_version: Version
    to: Version
    due_at: When


class Respond(Edit):
    decision: Literal["accept", "decline", "return", "recall"]


def accepting():
    return not settings.GX_DRAFT_REVIEW_PAUSED


def qualified(a):
    return (
        access.granted(a.team, "procurement", "draftreview", "decide_draft")
        .filter(role__in=PROCURE)
        .order_by("pk")
    )


def _authorized(a, r):
    return (
        qualified(a)
        .filter(pk=r.reviewer_id, version=r.scope["reviewer_version"], grant_id=r.scope["grant"])
        .exists()
    )


def return_revoked(a):
    """A clock tick can end a revoked invitation. It cannot select or appoint anyone."""
    changes = []
    for r in active(a):
        if (
            not _authorized(a, r)
            and access.active(a.team).filter(pk=r.requester_id, role__in=FOLLOW).exists()
        ):
            changes.append(
                _return(r, r.requester, "资格变化，退回重核", "原选用授权已经失效，交由原主责重新安排")
            )
    return changes


def records(a):
    return DraftReview.objects.filter(job__team_id=a.team).select_related(
        "job", "job__owner", "job__pending", "requester", "reviewer"
    )


def active(a):
    return records(a).filter(job__state__in=["offered", "accepted"])


def one(a, uid):
    return found(records(a).filter(job_id=uid).first())


def protected(a, pk):
    # Archived standalone selections and old, unscoped work retain their original semantics.
    return (
        records(a).filter(inquiry=pk).exists()
        or helpdesk.records(a)
        .filter(inquiry=pk, scope__requires_review=True)
        .exclude(job__state="returned")
        .exists()
    )


def snapshot(r):
    return jobs.details(r.job) | dict(
        inquiry=str(r.inquiry),
        requester=r.requester.name,
        reviewer=r.reviewer.name,
        reviewer_id=r.reviewer_id,
        requester_id=r.requester_id,
        scope=r.scope,
    )


def _change(r, before, reason):
    if before:
        r.job.version += 1
    r.job.save()
    if not before:
        r.save()
    return Change(
        "draft_review", str(r.job_id), r.job.version, before, snapshot(r), str(r.inquiry), reason
    )


def _bound(a, q, drafts, h, draft):
    d = next((x for x in drafts if x["id"] == str(draft) and x["current"]), None)
    if not d or q["holds"] or q["pending_id"] or helpdesk.active(a).filter(inquiry=q["id"]).exists():
        return None
    if h and h.scope.get("proposal") and h.scope.get("delivered", {}).get("draft") != d["id"]:
        return None
    check = helpdesk.verified(h, q, d["link"], d["binding"], d["check_version"])
    if not check or check["cost"] != d["cost"]:
        return None
    proof = access.proof(a, "rate_check", d["link"], d["check_version"])
    if check["receipt"] != proof["receipt"] or proof["actor"] != h.job.owner_id:
        return None
    event = access.history(a, "draft", d["id"])["events"][0]
    if any(
        event["after"].get(k) != d[k]
        for k in ("link", "sequence", "binding", "sale", "cost", "profit", "valid_before")
    ):
        return None
    return {
        k: d[k]
        for k in (
            "reference",
            "link",
            "code",
            "sequence",
            "sale",
            "cost",
            "profit",
            "gross_kg",
            "chargeable",
            "currency",
            "valid_before",
            "binding",
            "check_version",
            "transfer",
            "days",
            "transfer_policy",
            "requirement",
        )
    } | dict(
        draft=d["id"],
        draft_version=d["version"],
        version=q["version"],
        basis=q["basis"],
        check_receipt=check["receipt"],
        handback=str(h.pk),
        draft_receipt=event["receipt"],
        draft_reason=event["reason"],
    )


def _limit(draft, deadline):
    expiry = datetime.fromisoformat(draft["valid_before"])
    return min(expiry, datetime.fromisoformat(deadline)) if deadline else expiry


def last_minute(at, draft, deadline):
    """The picker takes whole minutes. Both ends of the allowed interval are open."""
    last = (_limit(draft, deadline) - timedelta(microseconds=1)).replace(second=0, microsecond=0)
    return iso(last) if last > at else None


def submit(a, p, q, drafts, h, deadline, name):
    allowed(a.id == q["owner_id"] and a.id != p.to)
    require(accepting(), "维护期间暂停新送选。可保留稿件或继续办理在途送选。")
    require(p.version == q["version"])
    target = qualified(a).filter(pk=p.to).first()
    allowed(target)
    requester = access.colleague(a, a.id, SELL)
    previous = records(a).filter(inquiry=p.id).last()
    require(
        not previous or previous.job.state not in ("offered", "accepted"),
        "本票已有送选，先查看现有进展。",
    )
    require(not any(d["selected"] for d in drafts), "已有当前选用的正式稿。")
    scope = _bound(a, q, drafts, h, p.draft)
    require(
        scope and scope["link"] == str(p.link) and scope["draft_version"] == p.draft_version,
        "请指定这次核价交回的当前有效稿。",
    )
    require(
        a.at < p.due_at < _limit(scope, deadline),
        "交回时间须在当前时刻之后，并早于稿件失效和客户回复期限。",
    )
    allowed(office.reviewers(a, scope, qualified(a)).filter(pk=p.to).exists())
    scope.update(name)
    if policy := office.rule(a, scope):
        scope["policy"] = policy
    scope.update(
        requester_version=requester.version, reviewer_version=target.version, grant=target.grant_id
    )

    def apply():
        task = jobs.open_job(a, "draft_review", requester, a.at, p.due_at)
        task.pending, task.state = target, "offered"
        r = DraftReview(job=task, inquiry=p.id, requester=requester, reviewer=target, scope=scope)
        return [_change(r, {}, p.reason)]

    return Plan(
        "只送这一稿供内部选用",
        dict(
            scope=scope,
            contact_owner=requester.name,
            reviewer=target.name,
            due_at=iso(p.due_at),
            deadline=deadline,
            previous=str(previous.job_id) if previous else None,
        ),
        apply,
    )


def invalidity(a, r, q, drafts, h):
    if r.job.due_at <= a.at:
        return "已过交回期限，请退回后重新商定时间。"
    if not _authorized(a, r):
        return "指定人的选用资格已变化，请由对客主责收回并重新安排。"
    if (
        r.requester_id != q["owner_id"]
        or not access.active(a.team)
        .filter(pk=r.requester_id, role__in=SELL, version=r.scope["requester_version"])
        .exists()
    ):
        return "原销售职责已变，请由现主责重新安排。"
    if (
        r.scope.get("policy", {}) != office.rule(a, r.scope)
        or not office.reviewers(a, r.scope, qualified(a)).filter(pk=r.reviewer_id).exists()
    ):
        return "本次预计毛利或主管把关要求已变，请收回后重核。"
    facts = _bound(a, q, drafts, h, r.scope["draft"])
    if not facts or any(r.scope[k] != v for k, v in facts.items()):
        return "询价、稿版或核价依据已变，不能选用旧稿。请交还销售核实。"
    return ""


def _return(r, person, outcome, reason):
    before = snapshot(r)
    r.job.owner, r.job.pending = person, None
    r.job.state, r.job.outcome = "returned", outcome
    return _change(r, before, reason)


def respond(a, p, r, q, drafts, h):
    task = r.job
    require(p.version == task.version and task.state in ("offered", "accepted"))
    if p.decision == "recall":
        allowed(q["owner_id"] == a.id and a.role in SELL)
    else:
        allowed(a.id == r.reviewer_id and a.role in PROCURE)
        if p.decision == "return":
            allowed(task.state == "accepted" and task.owner_id == a.id)
        else:
            allowed(task.state == "offered" and task.pending_id == a.id)
        if p.decision == "accept":
            issue = invalidity(a, r, q, drafts, h)
            require(not issue, issue)
    title = {"accept": "接手选稿", "decline": "拒绝接手", "return": "退回补核", "recall": "收回送选"}[
        p.decision
    ]
    before = snapshot(r)
    step = jobs.transition(a, task, "release" if p.decision == "return" else p.decision, q["owner_id"])
    owner = access.colleague(a, q["owner_id"], FOLLOW)

    def apply():
        if p.decision != "accept":
            return [_return(r, owner, title, p.reason)]
        jobs.set_assignment(task, step)
        return [_change(r, before, p.reason)]

    return Plan(
        title, dict(before=before, contact_owner=owner.name, version=q["version"], effect=title), apply
    )


def finish(a, p, q, drafts, h):
    require(
        p.review and p.review_version and p.draft and p.draft_version,
        "本票须从指定送选接手，只能确认被委托的这一稿。",
    )
    r = one(a, p.review)
    allowed(r.reviewer_id == a.id and r.job.owner_id == a.id)
    require(
        r.job.state == "accepted" and r.job.version == p.review_version and r.inquiry == p.id,
        "请先核对当前送选与接手记录。",
    )
    scope = Bounds.all("select", [f"{r.scope['draft']}/{r.scope['draft_version']}/{r.scope['link']}"])
    require(
        scope.permits("select", f"{p.draft}/{p.draft_version}/{p.link}"),
        "只能选用本次交办的指定稿。",
    )
    issue = invalidity(a, r, q, drafts, h)
    require(not issue, issue)
    before = snapshot(r)
    step = jobs.transition(a, r.job, "finish", q["owner_id"], proven=True)

    def apply():
        jobs.set_assignment(r.job, step)
        r.job.outcome = "已内部选用"
        return [_change(r, before, p.reason)]

    return Plan("确认内部选用指定稿", {"review": before}, apply)


def for_owner(a, uid, new_owner, reason):
    return [
        _return(r, access.colleague(a, new_owner), "对客主责已变，退回重核", reason)
        for r in active(a).filter(inquiry=uid).exclude(requester_id=new_owner)
    ]


def substitute(a, member, replacement, reason):
    items = list(active(a).filter(Q(reviewer_id=member) | Q(requester_id=member)).order_by("pk"))

    def apply():
        return [
            _return(
                r,
                access.colleague(a, replacement if r.requester_id == member else r.requester_id),
                "人员离岗，退回重核",
                reason,
            )
            for r in items
        ]

    return {str(r.job_id): r.job.version for r in items}, apply
