# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""One short replacement duty. No borrowed sales identity or supplier data."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from django.conf import settings
from core import access, jobs
from core.contracts import Change, Edit, OPS, Plan, SELL, Version, When, allowed, found, iso, require
from . import office, helpdesk
from .models import Cover


class Offer(Edit):
    to: Version
    buyer: Version
    until: When
    due_at: When


class Handle(Edit):
    inquiry: UUID
    decision: Literal["accept", "decline", "recall", "ask", "release"]


def records(a):
    return Cover.objects.filter(job__team_id=a.team).select_related(
        "job__owner", "job__pending", "principal", "worker", "buyer"
    )


def open_items(a):
    return records(a).filter(job__state__in=("offered", "accepted"))


def visible(a, pk):
    c = found(records(a).filter(pk=pk).first())
    allowed(a.id in (c.principal_id, c.worker_id))
    return c


def info(c):
    return jobs.details(c.job) | dict(
        inquiry=str(c.inquiry),
        principal=c.principal.name,
        worker=c.worker.name,
        buyer=c.buyer.name,
        scope={k: v for k, v in c.scope.items() if k not in ("boundary", "grant")},
    )


def changes(c, before, reason):
    if before:
        c.job.version += 1
    c.job.save()
    c.save()
    return Change("cover", str(c.pk), c.job.version, before, info(c), str(c.inquiry), reason)


def staff(a):
    return office.granted(a, "ask_for").filter(role=OPS)


def offer(a, p, q, boundary):
    allowed(not settings.GX_WORK_PAUSED and a.id == q["owner_id"] and a.role in SELL)
    require(
        p.version == q["version"]
        and not q["pending_id"]
        and not q["holds"]
        and a.at < p.until <= p.due_at,
        "请核实本人负责的询价、代办结束和核价交回时限。",
    )
    require(
        not open_items(a).filter(inquiry=p.id).exists()
        and not helpdesk.active(a).filter(inquiry=p.id).exists(),
        "此票正在代办或核价，请先查看原交办。",
    )
    require(not office.terms(a).full_price, "不能把整份定价交给代办人。")
    principal = access.colleague(a, a.id, SELL)
    worker = found(staff(a).filter(pk=p.to).first())
    buyer = found(office.authorized_buyers(a).filter(pk=p.buyer).first())
    scope = dict(
        reference=q["reference"],
        version=p.version,
        requirement="仅代为向指定同事提请一次核价，不代定价、不接手客户。",
        buyer_id=buyer.id,
        buyer_version=buyer.version,
        worker_id=worker.id,
        worker_version=worker.version,
        grant=worker.grant_id,
        principal_version=a.authority,
        boundary=boundary,
        due_at=iso(p.due_at),
    )

    def apply():
        job = jobs.open_job(a, "cover", principal, a.at, p.until)
        job.state, job.pending = "offered", worker
        return [
            changes(
                Cover(
                    job=job, principal=principal, worker=worker, buyer=buyer, inquiry=p.id, scope=scope
                ),
                {},
                p.reason,
            )
        ]

    return Plan(
        "限时代办提请核价",
        dict(scope=scope, until=iso(p.until), to=worker.name, buyer=buyer.name, contact_owner=a.name),
        apply,
    )


def authorized(a, c, q):
    return (
        q["owner_id"] == c.principal_id
        and q["version"] == c.scope["version"]
        and c.principal.enabled
        and c.principal.role in SELL
        and c.principal.version == c.scope["principal_version"]
        and staff(a)
        .filter(pk=c.worker_id, version=c.scope["worker_version"], grant_id=c.scope["grant"])
        .exists()
        and office.authorized_buyers(a).filter(pk=c.buyer_id, version=c.scope["buyer_version"]).exists()
        and not office.terms(a).full_price
    )


def back(a, c, person, reason):
    before = info(c)
    c.job.owner = person
    c.job.pending = None
    c.job.state, c.job.outcome = "returned", reason
    return changes(c, before, reason)


def handle(a, p, q, boundary):
    c = visible(a, p.id)
    require(
        c.inquiry == p.inquiry and c.job.version == p.version and c.job.state in ("offered", "accepted")
    )
    before = info(c)
    effect = {
        "accept": "接下代办",
        "decline": "拒绝代办",
        "recall": "返岗接回",
        "release": "提前交还",
        "ask": "代为提请核价",
    }[p.decision]
    if p.decision in ("accept", "ask"):
        allowed(a.id == c.worker_id and authorized(a, c, q) and c.scope["boundary"] == boundary)
    if p.decision == "ask":
        require(
            c.job.state == "accepted"
            and c.job.owner_id == a.id
            and not c.scope.get("placed")
            and a.at < c.job.due_at,
            "代办已结束或已提请。",
        )
        ask = helpdesk.Ask(
            id=c.inquiry,
            version=q["version"],
            to=c.buyer_id,
            due_at=datetime.fromisoformat(c.scope["due_at"]),
            reason=p.reason,
        )
        request = helpdesk.ask(a, ask, q, [], boundary, cover=c)

        def place():
            results = request.apply()
            c.scope = c.scope | dict(placed=results[0].object)
            return [changes(c, before, p.reason), *results]

        return Plan(
            effect,
            dict(
                before=before,
                to=c.buyer.name,
                contact_owner=q["owner"],
                due_at=c.scope["due_at"],
                effect="仅交核价，客户仍由原销售负责。",
            ),
            place,
        )
    step = jobs.transition(a, c.job, p.decision, q["owner_id"])

    def apply():
        jobs.set_assignment(c.job, step)
        c.job.outcome = effect
        return [changes(c, before, p.reason)]

    return Plan(effect, dict(before=before, contact_owner=q["owner"], effect=effect), apply)
