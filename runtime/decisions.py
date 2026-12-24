# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""One personal projection per inquiry, derived from a real returned rate check."""

from core import access
from core.contracts import COST, SELL, Column, Topic, allowed
from modules.pricing import api as pricing
from modules.procurement.api import helpdesk, chosen
from . import buying, tracking


def returned(a, pk=None):
    items = helpdesk.records(a).filter(job__state="done")
    if pk:
        items = items.filter(inquiry=pk)
    return items


def involved(a):
    if a.role not in COST:
        return False
    return (
        returned(a).filter(requester_id=a.id).exists() or returned(a).filter(job__owner_id=a.id).exists()
    )


def latest(a, pk=None):
    result = {}
    items = list(returned(a, pk))
    order = access.completion_order(a, "help", [h.pk for h in items])
    for h in sorted(items, key=lambda item: order[str(item.pk)], reverse=True):
        result.setdefault(h.inquiry, h)
    return result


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


def options(a, q, offers, h):
    drafts = pricing.rows(a, q, offers, chosen(a, q["id"]))
    checks = {c["link"]: c for c in h.checks}
    results = []
    for index, r in enumerate(sorted(offers, key=lambda o: o["code"])):
        c = checks.get(r["link"])
        verified = bool(
            c
            and h.basis == q["basis"]
            and r["checked"]
            and c["binding"] == r["binding"]
            and c["version"] == r["check_version"]
        )
        prior = [d for d in drafts if d["link"] == r["link"]]
        current = prior.pop(0) if verified and prior and prior[0]["current"] else None
        previous = compact(prior[0]) if prior else None
        base = current or previous
        results.append(
            dict(
                label="甲乙丙丁戊己庚辛壬癸"[index] if index < 10 else r["code"],
                code=r["code"],
                supplier=r["supplier"],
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


def rows(a, pk=None):
    allowed(a.role in COST)
    results = []
    for uid, h in latest(a, pk).items():
        q, _, offers = buying.evaluate(a, uid)
        seller = a.id == q["owner_id"] and a.role in SELL
        if not seller and a.id != h.job.owner_id:
            continue
        choices = options(a, q, offers, h)
        check = access.history(a, "help", str(h.pk))["events"][-1]
        state = "price" if any(o["verified"] for o in choices) else "hold"
        if any(o["current"] for o in choices):
            state = "priced"
        if not seller:
            state = "returned"
        results.append(
            dict(
                inquiry=q["id"],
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
                options=choices,
                due_at=tracking.reply_deadline(q),
                replied_at=q["replied_at"],
                route=q["route"],
                gross_kg=q["gross_kg"],
                preference=q["preference"],
                transfer_policy=q["transfer_policy"],
                service=q["service"],
                checks=h.checks,
            )
        )
    return sorted(results, key=lambda x: (x["due_at"] or "z", x["inquiry"]))


KEYS = "inquiry reference customer owner seller version basis state checker checked_at receipt options due_at replied_at route gross_kg preference transfer_policy service checks"
LABELS = "询价 客户参考 客户 对客主责 本人定价 当前版本 本票依据 当前环节 核价人 交回时间 交回回执 比选明细 回复期限 已回复时间 航线 毛重 客户原话 中转要求 服务范围 核价凭据"
TOPIC = Topic(
    "decisions",
    "我的工作项",
    "本人已核价的内部定价决定和办理进展",
    "decisions",
    {k: Column(label) for k, label in zip(KEYS.split(), LABELS.split(), strict=True)},
    COST,
    rows,
    ("draft.save",),
)
