# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""One bounded procurement hand-off, verified against the existing decision receipts."""

from datetime import datetime
from typing import Literal
from uuid import UUID
from core.work import Bounds
from django.conf import settings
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
from . import office


class Ask(Edit):
    to: Version
    due_at: When
    targets: list[UUID] | None = None


class Respond(Edit):
    decision: Literal["accept", "decline", "return", "release"]
    draft: UUID | None = None
    draft_version: Version | None = None
    recipient: Version | None = None
    contact_version: Version | None = None


def records(a):
    return RateHelp.objects.filter(job__team_id=a.team).select_related(
        "job", "job__owner", "job__pending", "requester"
    )


def active(a):
    return records(a).filter(job__state__in=["offered", "accepted"])


def returned(a, pk=None):
    items = records(a).filter(job__state="done")
    return items.filter(inquiry=pk) if pk else items


def _newest_first(a, records):
    items = list(records)
    order = access.completion_order(a, "help", [h.pk for h in items])
    return sorted(items, key=lambda h: order[str(h.pk)], reverse=True)


def latest(a, pk=None):
    result = {}
    for h in _newest_first(a, returned(a, pk)):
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
        requester_id=h.requester_id,
        scope={k: v for k, v in h.scope.items() if k not in ("expected", "boundary", "originals")},
        checks=h.checks,
    )


def history(a, uid, *, limit=None):
    rows = []
    for h in _newest_first(a, records(a).filter(inquiry=uid))[:limit]:
        row = snapshot(h)
        if h.job.state == "returned":
            row["reason"] = access.history(a, "help", str(h.pk))["events"][-1]["reason"]
        rows.append(row)
    return rows


def _change(h, before, reason):
    if before:
        h.job.version += 1
    h.job.save()
    h.save()
    return Change("help", str(h.job_id), h.job.version, before, snapshot(h), str(h.inquiry), reason)


def needs_help(a, q, offers):
    if q["holds"]:
        return False
    if not any(r["eligible"] for r in offers) or any(r["transfer_pending"] for r in offers):
        return True
    # The latest round can be returned even while an older, different offer is still usable.
    rounds = _newest_first(a, records(a).filter(inquiry=q["id"]))
    if not rounds or rounds[0].job.state == "returned":
        return True
    delivered = rounds[0]
    if office.terms(a).full_price:
        draft = delivered.scope.get("delivered") or {}
        if (
            draft.get("owner_id") != q["owner_id"]
            or not draft.get("valid_before")
            or a.at >= datetime.fromisoformat(draft["valid_before"])
        ):
            return True
    return any(
        r["eligible"]
        and not (r["checked"] and verified(delivered, q, r["link"], r["binding"], r["check_version"]))
        for r in offers
    )


def confirmed(a, h, rate):
    """A previous receipt counts only on explicit handback by its actual checker."""
    if not rate["checked"]:
        return None
    proof = access.proof(a, "rate_check", rate["link"], rate["check_version"])
    if proof["actor"] != h.job.owner_id:
        return None
    prior = h.scope.get("prior", {}).get(rate["link"])
    if proof["at"] < h.job.opened_at and proof["receipt"] != prior:
        return None
    return dict(
        code=rate["code"],
        link=rate["link"],
        version=rate["check_version"],
        binding=rate["binding"],
        cost=rate["cost"],
        receipt=proof["receipt"],
        reconfirm=proof["receipt"] == prior,
    )


def bounded(h, rows):
    return [r for r in rows if not h.scope.get("fixed") or r["link"] in h.scope["links"]]


def assert_grant(a, h, offer):
    require(h.scope.get("worker_version") == a.authority, "接手资格已变，请退回重新安排。")
    require(h.scope.get("boundary") and h.job.due_at > a.at, "本次范围或时限需重新确认，请退回。")
    qualification(a, h)
    grant = Bounds.all("check", h.scope.get("expected", []))
    require(grant.permits("check", offer["sha"]), "本次未委托这一份回价，请原主责重新安排。")
    if h.scope.get("fixed"):
        require(
            h.scope["fixed"].get(offer["link"]) == offer["link_version"], "原件关联或委托范围已变化。"
        )


def coverage(a, h, rates, missing):
    """The receipt set is exact, including the authorized but not yet linked originals."""
    rates = bounded(h, rates)
    if h.scope.get("fixed"):
        missing = []
    pending = [r for r in rates if r["transfer_pending"]]
    eligible = sorted((r for r in rates if r["eligible"]), key=lambda r: r["link"])
    expected = set(h.scope.get("expected", ()))
    scope = Bounds.all("check", expected)
    actual = {r["sha"] for r in eligible + pending + missing}
    checked = [c for r in eligible if (c := confirmed(a, h, r))]
    ready = {c["link"] for c in checked}
    return dict(
        total=len(expected),
        done=len(checked),
        missing=[r["code"] for r in missing],
        pending=[r["code"] for r in pending],
        recheck=[r["link"] for r in eligible if r["checked"] and r["link"] not in ready],
        permitted=[r["link"] for r in eligible if r["sha"] in expected and a.at < h.job.due_at],
        checks=checked,
        complete=bool(checked)
        and not missing
        and not pending
        and set(h.scope["links"]) <= ready
        and actual == expected
        and scope.complete(r["sha"] for r in eligible if r["link"] in ready),
    )


def ask(a, p, q, offers, boundary, *, cover=None):
    allowed(
        q["owner_id"] == a.id
        if not cover
        else cover.worker_id == a.id and cover.inquiry == p.id and cover.principal_id == q["owner_id"]
    )
    require(not settings.GX_WORK_PAUSED, "维护期间暂停新委托，已有委托仍可办理。")
    require(p.version == q["version"] and p.due_at > a.at, "请核实询价版本和未来的交回时间。")
    require(not active(a).filter(inquiry=p.id).exists(), "已有人跟进核价，请查看原协助。")
    full = office.terms(a).full_price
    target = found(office.authorized_buyers(a, full=full).filter(pk=p.to).first())
    require(target.pk != a.id, "本人可直接核价。")
    require(not q["holds"], "客户补件待核，请先处理。")
    require(needs_help(a, q, offers), "当前没有需要核价的可用方案。")
    who = access.colleague(a, q["owner_id"])
    fixed = {}
    requirement = "核对本票现有可用运价并交回有效核价回执，不得联系供应商"
    if p.targets is not None:
        ids = {str(pk) for pk in p.targets}
        offers = [r for r in offers if r["link"] in ids and (r["eligible"] or r["transfer_pending"])]
        require(offers and len(ids) == len(p.targets) == len(offers), "请逐份指定本票当前可核回价。")
        fixed = {r["link"]: r["link_version"] for r in offers}
        requirement = (
            "只核对 " + "、".join(sorted(r["code"] for r in offers)) + "，逐份交回，不联系供应商"
        )
    if full:
        requirement += "，同时交回一份有效的内部售价稿"
    scope = dict(
        proposal=target.grant_id if full else None,
        worker_version=target.version,
        free_choice=target.id if not cover else None,
        cover=str(cover.pk) if cover else None,
        ordinary=office.eligible(q),
        customer=q["customer_code"],
        fixed=fixed,
        boundary=boundary,
        requires_review=True,
        reference=q["reference"],
        gross_kg=q["gross_kg"],
        service=q["service"],
        route=q["route"],
        requirement=requirement,
        links=sorted(r["link"] for r in offers if r["eligible"] or r["transfer_pending"]),
        prior={
            r["link"]: access.proof(a, "rate_check", r["link"], r["check_version"])["receipt"]
            for r in offers
            if r["checked"]
        },
    )

    def apply():
        task = jobs.open_job(a, "rates", who, a.at, p.due_at)
        task.pending, task.state = target, "offered"
        h = RateHelp(
            job=task,
            requester=cover.worker if cover else who,
            inquiry=p.id,
            basis=q["basis"],
            scope=scope,
        )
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


def qualification(a, h):
    full = bool(h.scope.get("proposal"))
    require(full == office.terms(a).full_price, "企业分工已变，请收回并重新安排。")
    if full:
        allowed(
            office.granted(a, "price_for")
            .filter(pk=a.id, role__in=PROCURE, grant_id=h.scope["proposal"])
            .exists()
        )


def respond(a, p, h, q, rates, missing, supplements, delivered, originals):
    task = h.job
    require(task.version == p.version and task.state in ("accepted", "offered"))
    before = snapshot(h)
    require(
        (p.recipient is None and p.contact_version is None)
        or (p.recipient, p.contact_version) == (q["owner_id"], q["version"]),
        "交接人或本票已变化，请先退出编辑并按最新接收人重核。",
    )
    checks = []
    if p.decision in {"accept", "decline"}:
        allowed(task.state == "offered" and task.pending_id == a.id)
    else:
        allowed(task.state == "accepted" and task.owner_id == a.id)
    require(
        bool(delivered) == bool(p.decision == "return" and h.scope.get("proposal")),
        "须交齐核价和受托的指定售价稿。",
    )
    require(bool(delivered) or (p.draft is None and p.draft_version is None), "本次未委托交回售价稿。")
    if p.decision in {"accept", "return"}:
        qualification(a, h)
        require(h.scope.get("worker_version") == a.authority, "接手资格已变，请退回重新安排。")
        require(h.basis == q["basis"] and not q["holds"], "依据已变，请明确退回，由本票主责重新核定。")
        require(h.scope.get("boundary"), "旧委托范围不明确，请退回重核。")
        if h.scope.get("fixed"):
            rates, missing = bounded(h, rates), []
            require(
                h.scope["fixed"] == {r["link"]: r["link_version"] for r in rates}, "指定原件已变化。"
            )
    expected = sorted(
        {r["sha"] for r in rates if r["eligible"] or r["transfer_pending"]} | {r["sha"] for r in missing}
    )
    if p.decision == "return":
        progress = coverage(a, h, rates, missing)
        require(not missing, "还有本票适用的回价未关联，请核对获准原件。")
        require(progress["complete"], "缺少当前有效方案、本人核价或补证，请重新核实或说明原因退回。")
        checks = progress["checks"]
    # Only the current buyer can see this in the signed preview. No unlinked originals in handoff.
    included = {c["link"] for c in checks}
    deferred = sorted(
        [s["code"], s["sha"]] for s in supplements if s["matches"] and s["parent_link"] in included
    )
    held, progress_at_return = [], None
    if p.decision == "release":
        # Retain the gap, not a deliverable. Unlinked material stays outside the sales scope.
        rates = bounded(h, rates)
        count = coverage(a, h, rates, [])
        held = count["checks"]
        checked = {c["link"] for c in held}
        remaining = sorted(
            r["code"]
            for r in rates
            if (r["transfer_pending"] or r["eligible"]) and r["link"] not in checked
        )
        progress_at_return = dict(
            checked=sorted(c["code"] for c in held),
            remaining=remaining,
            unresolved=max(0, count["total"] - len(held) - len(remaining)),
        )
    action = {
        "accept": "接手核价",
        "decline": "谢绝协助",
        "return": "交回核价结果",
        "release": "说明原因并退回",
    }[p.decision]

    step = jobs.transition(
        a, task, "finish" if p.decision == "return" else p.decision, q["owner_id"], proven=bool(checks)
    )

    def apply():
        jobs.set_assignment(task, step)
        if p.decision == "accept":
            h.scope = h.scope | {"expected": expected, "total": len(expected), "originals": originals}
        else:
            h.scope = h.scope | dict(recipient_id=q["owner_id"], recipient=q["owner"])
            task.outcome = action
            if delivered:
                h.scope = h.scope | dict(delivered=delivered)
            if checks:
                h.scope = h.scope | {"links": [c["link"] for c in checks], "total": len(checks)}
            elif p.decision == "release":
                # An explicit return is not a delivery. Keep its progress on the original event.
                h.scope = h.scope | {"checked_count": len(held), "progress": progress_at_return}
        h.checks = checks
        return [_change(h, before, p.reason)]

    return Plan(
        action,
        dict(
            before=before,
            checks=checks,
            held=held,
            progress=progress_at_return,
            delivered=delivered,
            deferred_proofs=deferred,
            contact_owner=q["owner"],
            contact_id=q["owner_id"],
            version=q["version"],
            effect=action,
            expected=expected if p.decision == "accept" else [],
            missing=[r["code"] for r in missing],
        ),
        apply,
    )


def recall(a, p, h, q):
    allowed(a.id == q["owner_id"])
    require(p.version == h.job.version)
    step = jobs.transition(a, h.job, "recall", q["owner_id"])
    before = snapshot(h)

    def apply():
        jobs.set_assignment(h.job, step)
        h.job.outcome = "主责收回，未交齐"
        return [_change(h, before, p.reason)]

    return Plan(
        "收回本次核价",
        dict(
            before=before,
            version=q["version"],
            contact_owner=q["owner"],
            contact_id=a.id,
            effect="已有核价记录保留，未正式交齐",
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
                if h.job.state == "accepted":
                    h.scope = h.scope | {"worker_version": h.job.owner.version}
                if h.job.pending_id == replacement:
                    h.job.pending = None
                    h.job.state, h.job.outcome = "returned", "替补可直接核价"
            changes.append(_change(h, before, reason))
        return changes

    return {str(h.pk): h.job.version for h in items}, apply
