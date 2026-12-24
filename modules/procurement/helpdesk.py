# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""One bounded procurement hand-off, verified against the existing decision receipts."""

from typing import Literal
from django.db.models import Q

from core import access, jobs
from core.contracts import (
    Change,
    Edit,
    FOLLOW,
    PROCURE,
    Plan,
    When,
    Version,
    allowed,
    found,
    require,
    iso,
)
from .models import RateHelp


class Ask(Edit):
    to: Version
    due_at: When


class Respond(Edit):
    decision: Literal["accept", "decline", "return", "release"]


def records(a):
    return RateHelp.objects.filter(job__team_id=a.team).select_related(
        "job", "job__owner", "job__pending", "requester"
    )


def active(a):
    return records(a).filter(job__state__in=["offered", "accepted"])


def returned(a, pk=None):
    items = records(a).filter(job__state="done")
    return items.filter(inquiry=pk) if pk else items


def latest(a, pk=None):
    result = {}
    items = list(returned(a, pk))
    order = access.completion_order(a, "help", [h.pk for h in items])
    for h in sorted(items, key=lambda item: order[str(item.pk)], reverse=True):
        result.setdefault(h.inquiry, h)
    return result


def verified(h, q, link, binding, version):
    if not h or h.basis != q["basis"]:
        return None
    return next(
        (
            c
            for c in h.checks
            if c["link"] == link and c["binding"] == binding and c["version"] == version
        ),
        None,
    )


def one(a, pk):
    return found(records(a).filter(pk=pk).first())


def snapshot(h):
    return jobs.details(h.job) | dict(
        id=str(h.job_id),
        reference=h.scope["reference"],
        requester=h.requester.name,
        inquiry=str(h.inquiry),
        basis=h.basis,
        scope=h.scope,
        checks=h.checks,
    )


def _change(h, before, reason):
    if before:
        h.job.version += 1
    h.job.save()
    h.save()
    return Change("help", str(h.job_id), h.job.version, before, snapshot(h), str(h.inquiry), reason)


def ask(a, p, q, offers):
    allowed(q["owner_id"] == a.id)
    require(p.version == q["version"] and p.due_at > a.at, "请核实询价版本和未来的交回时间。")
    require(not active(a).filter(inquiry=p.id).exists(), "已有人跟进核价，请查看原协助。")
    target = access.colleague(a, p.to, PROCURE)
    require(target.pk != a.id, "本人可直接核价。")
    require(not q["holds"], "客户补件待核，请先处理。")
    who = access.colleague(a, a.id)
    scope = dict(
        requires_review=True,
        reference=q["reference"],
        service=q["service"],
        route=q["route"],
        requirement="核对本票现有可用运价并交回有效核价回执，不得联系供应商",
        links=sorted(x["link"] for x in offers if x["eligible"] and not x["checked"]),
    )
    require(scope["links"] or not offers, "当前没有需要核价的可用方案。")

    def apply():
        task = jobs.open_job(a, "rates", who, a.at, p.due_at)
        task.pending, task.state = target, "offered"
        h = RateHelp(job=task, requester=who, inquiry=p.id, basis=q["basis"], scope=scope)
        return [_change(h, {}, p.reason)]

    return Plan(
        "请同事核价",
        dict(
            scope=scope,
            id=q["id"],
            version=q["version"],
            contact_owner=who.name,
            to=target.name,
            due_at=iso(p.due_at),
        ),
        apply,
    )


def respond(a, p, h, q, rates):
    task = h.job
    require(task.version == p.version and task.state in ("accepted", "offered"))
    before = snapshot(h)
    checks = []
    if p.decision in {"accept", "decline"}:
        allowed(task.state == "offered" and task.pending_id == a.id)
    else:
        allowed(task.state == "accepted" and task.owner_id == a.id)
    if p.decision in {"accept", "return"}:
        require(h.basis == q["basis"] and not q["holds"], "依据已变，请明确退回，由本票主责重新核定。")
    if p.decision == "return":
        checked = {x["link"]: x for x in rates if x["eligible"]}
        expected = h.scope["links"] or sorted(checked)
        require(expected and set(expected) <= checked.keys(), "缺少当前有效方案，请重新核实或退回。")
        for link in expected:
            r = checked[link]
            require(r["checked"], "请先完成约定方案的核价。")
            receipt = access.proof(a, "rate_check", link, r["check_version"])
            require(
                receipt["actor"] == a.id and receipt["at"] >= task.opened_at,
                "须由本次接手人按当前依据核价。",
            )
            checks.append(
                dict(
                    code=r["code"],
                    link=link,
                    version=r["check_version"],
                    binding=r["binding"],
                    cost=r["cost"],
                    receipt=receipt["receipt"],
                )
            )
    action = {
        "accept": "接手核价",
        "decline": "谢绝协助",
        "return": "交回核价结果",
        "release": "说明原因并退回",
    }[p.decision]

    def apply():
        if p.decision == "accept":
            task.owner = task.pending
            task.state = "accepted"
        else:
            task.state = "done" if checks else "returned"
            task.outcome = action
        task.pending = None
        h.checks = checks
        return [_change(h, before, p.reason)]

    return Plan(
        action,
        dict(
            before=before, checks=checks, contact_owner=q["owner"], version=q["version"], effect=action
        ),
        apply,
    )


def changes_for_handover(a, q, reason):
    changes = []
    for h in active(a).filter(inquiry=q["id"], job__state="offered"):
        if h.job.owner_id != q["owner_id"]:
            before = snapshot(h)
            h.job.owner = access.colleague(a, q["owner_id"])
            if h.job.pending_id == h.job.owner_id:
                h.job.pending = None
                h.job.state, h.job.outcome = "returned", "新主责可直接核价"
            changes.append(_change(h, before, reason))
    return changes


def substitute(a, person, replacement, reason):
    items = list(active(a).filter(Q(job__owner_id=person) | Q(job__pending_id=person)).order_by("pk"))

    def apply():
        changes = []
        for h in items:
            before = snapshot(h)
            if h.job.pending_id == person:
                h.job.pending = None
                h.job.state, h.job.outcome = "returned", "待接人离岗，退回原主责"
            if h.job.owner_id == person:
                h.job.owner = access.colleague(
                    a, replacement, PROCURE if h.job.state == "accepted" else FOLLOW
                )
                if h.job.pending_id == replacement:
                    h.job.pending = None
                    h.job.state, h.job.outcome = "returned", "替补可直接核价"
            changes.append(_change(h, before, reason))
        return changes

    return {str(h.pk): h.job.version for h in items}, apply
