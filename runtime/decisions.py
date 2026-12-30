# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""One personal projection per inquiry, derived from a real returned rate check."""

from datetime import datetime

from core import access
from core.contracts import COST, SELL, Column, Topic, allowed
from modules.pricing import api as pricing
from modules.inquiry import api as inquiry
from modules.procurement.api import helpdesk, reviews, office
from . import buying, tracking
from .presentation import offer_names


def assignments(a, pk=None):
    """Only new scoped cases or actual invitations. Preserve the legacy landing page."""
    for uid, h in helpdesk.latest(a, pk).items():
        r = reviews.records(a).filter(inquiry=uid).last()
        if not r and not h.scope.get("requires_review"):
            continue
        seller = a.role in SELL and a.id == inquiry.read(a, uid)["owner_id"]
        if seller or a.id == (r.reviewer_id if r else h.job.owner_id):
            yield uid, h, r, seller


def involved(a, pk=None):
    return a.role in COST and next(assignments(a, pk), None) is not None


def compact(draft):
    if draft is None:
        return None
    return {
        k: draft[k]
        for k in (
            "id",
            "link",
            "code",
            "sequence",
            "version",
            "version_basis",
            "gross_kg",
            "sale",
            "profit",
            "cost",
            "valid_before",
            "selected",
            "created",
            "chargeable",
        )
    }


def options(q, offers, h, drafts):
    results = []
    names = offer_names(offers)
    for r in sorted(offers, key=lambda o: (o["code"], o["link"])):
        c = helpdesk.verified(h, q, r["link"], r["binding"], r["check_version"])
        verified = bool(c and r["checked"])
        prior = [d for d in drafts if d["link"] == r["link"]]
        current = prior.pop(0) if verified and prior and prior[0]["current"] else None
        previous = compact(prior[0]) if prior else None
        base = current or previous
        results.append(
            dict(
                **names[r["link"]],
                code=r["code"],
                link=r["link"],
                days=r["days"],
                transfer=r["transfer"],
                cost=r["cost"],
                issues=r["issues"],
                verified=verified,
                eligible=r["eligible"],
                check_version=r["check_version"],
                receipt=c["receipt"] if verified else None,
                chargeable=r["chargeable"],
                security=r["security"],
                per_kg=r["per_kg"],
                freight=r["freight"],
                valid_before=r["valid_before"],
                previous=previous,
                current=compact(current),
                trial=pricing.trial(r["cost"], base["sale"], previous) if verified and base else None,
            )
        )
    return results


def review_history(a, r, owner_id):
    """Expose the same receipt trail to authorized participants on both surfaces."""
    allowed(a.id in (r.reviewer_id, owner_id))
    events = access.history(a, "draft_review", str(r.job_id))["events"]
    latest = events[-1]
    info = reviews.snapshot(r) | {k: latest[k] for k in ("receipt", "at", "actor", "reason")}
    info["events"] = [
        {k: e[k] for k in ("receipt", "actor", "reason", "at", "action", "version")} for e in events
    ]
    info["instruction"] = events[0]["reason"]
    info["previous"] = []
    for old in reviews.records(a).filter(inquiry=r.inquiry, pk__lt=r.pk).order_by("-pk"):
        if a.id not in (old.reviewer_id, old.requester_id, owner_id):
            continue
        result = access.history(a, "draft_review", str(old.job_id))["events"][-1]
        info["previous"].append(
            dict(
                draft=old.scope["draft"],
                code=old.scope["code"],
                sequence=old.scope["sequence"],
                outcome=old.job.outcome,
                **{k: result[k] for k in ("receipt", "at", "actor", "reason")},
            )
        )
    return info


def handoff(a, q, drafts, h, r, work):
    info = review_history(a, r, q["owner_id"])
    if r.job.state == "done":
        selected = any(d["id"] == r.scope["draft"] and d["selected"] for d in drafts)
        return ("selected" if selected else "historical"), info
    if r.job.state == "returned":
        return "sentback", info
    info["issue"] = reviews.invalidity(a, r, q, drafts, h)
    if task := work.get(str(r.job_id)):
        info["next_check"] = task["next_check"]
        info["level"] = task["level"]
    return ("stale" if info["issue"] else r.job.state), info


def rows(a, pk=None, *, prices=buying.priced, schedule=None):
    allowed(a.role in COST)
    results = []
    work = tracking.decision_clocks(a, schedule)
    for uid, h, r, seller in assignments(a, pk):
        q, _, offers, drafts = prices(a, str(uid))
        choices = options(q, offers, h, drafts)
        commissioned = h.scope.get("delivered")
        if commissioned:
            for o in choices:
                if o["current"] and o["current"]["id"] != commissioned["draft"]:
                    o["previous"], o["current"] = o["current"], None
        deadline = tracking.reply_deadline(q)
        for option in choices:
            if draft := option["current"]:
                draft["policy"] = office.rule(a, draft)
                draft["reviewers"] = (
                    list(
                        office.reviewers(a, draft, reviews.qualified(a))
                        .exclude(pk=a.id)
                        .values("id", "name")
                    )
                    if seller
                    else []
                )
                draft["latest_due"] = reviews.last_minute(a.at, draft, deadline)
        check = access.history(a, "help", str(h.pk))["events"][-1]
        state = "price" if any(o["verified"] for o in choices) else "hold"
        if commissioned:
            state = "hold"
        if any(o["current"] for o in choices):
            state = "priced"
        if not seller:
            # A completed handback is historical if even one of its receipts no longer applies.
            valid = sum(o["verified"] for o in choices)
            state = "returned" if valid and valid == len(h.checks) and not q["holds"] else "hold"
        review = None
        if r:
            state, review = handoff(a, q, drafts, h, r, work)
        results.append(
            dict(
                inquiry=q["id"],
                review=review,
                accepting=reviews.accepting(),
                reviewers=list(reviews.qualified(a).exclude(pk=a.id).values("id", "name"))
                if seller
                else [],
                next_check=work.get(q["id"], {}).get("next_check"),
                reference=q["reference"],
                customer=q["customer"],
                owner=q["owner"],
                seller=seller,
                version=q["version"],
                basis=q["basis"],
                state=state,
                checker=h.job.owner.name,
                checked_at=check["at"],
                receipt=check["receipt"],
                delivery=dict(
                    basis=h.basis,
                    commissioned=bool(commissioned),
                    gross_kg=h.scope.get("gross_kg"),
                    reason=check["reason"] if seller or h.job.owner_id == a.id else "",
                ),
                options=choices,
                due_at=deadline,
                overdue=bool(deadline and a.at >= datetime.fromisoformat(deadline)),
                reminder=work.get(q["id"], {}).get("level", ""),
                replied_at=q["replied_at"],
                route=q["route"],
                gross_kg=q["gross_kg"],
                ready_at=q["ready_at"],
                preference=q["preference"],
                transfer_policy=q["transfer_policy"],
                service=q["service"],
                checks=h.checks,
            )
        )
    return sorted(results, key=lambda x: (x["due_at"] or "z", x["inquiry"]))


KEYS = "inquiry reference customer owner seller version basis state checker checked_at receipt delivery options due_at replied_at route gross_kg ready_at preference transfer_policy service checks review reviewers next_check accepting overdue reminder"
LABELS = "询价 客户参考 客户 对客主责 本人定价 当前版本 本票依据 当前环节 核价人 交回时间 交回回执 交回依据与说明 比选明细 回复期限 已回复时间 航线 毛重 货好时间 客户原话 中转要求 服务范围 核价凭据 送选记录 可送选人 对客复查 可新送选 对客到期 提醒级别"
TOPIC = Topic(
    "decisions",
    "我的工作项",
    "本人已核价的内部定价决定和办理进展",
    "decisions",
    {k: Column(label) for k, label in zip(KEYS.split(), LABELS.split(), strict=True)},
    COST,
    rows,
    ("draft.save", "draft.submit", "draft.respond", "buy.select"),
)
