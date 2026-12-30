# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
from uuid import UUID

from core.contracts import COST, Change, Column, Edit, Plan, Topic, Version, allowed, require
from . import helpdesk as helpdesk
from . import reviews as reviews
from . import office as office
from . import cover as cover, facts as facts
from .domain import assess, calculate, weight_basis
from .transfer import assess_transfer, group, pending_supplements
from .models import RateCheck, Selection, Supplier


def available(a, q, docs):
    allowed(a.role in COST)
    vendors = {v["address"]: v for v in Supplier.objects.filter(team_id=a.team).values()}
    originals, replies = group(docs)
    messages = Counter(d["message_id"] for d in originals)
    rates = []
    for doc in originals:
        rate = assess(q, doc, vendors.get(doc["sender"]), a.at)
        supplements = replies.get((doc["sender"], doc["message_id"]), [])
        if doc["inquiry"] != q["id"] or messages[doc["message_id"]] > 1:
            rate["issues"].append("回价原件归属或消息标识待核")
        assess_transfer(q, doc, rate, supplements)
        rates.append(rate)
    totals = Counter(r["code"] for r in rates)
    for rate in rates:
        if totals[rate["code"]] != 1:
            rate["issues"].append("同一报价号有多个版本，需核对当前依据")
            rate["applicable"] = False
    return rates


def assess_batch(a, q, party, documents, *, linked=(), rates=()):
    """Assess the unlinked batch without turning candidates or proof replies into offers."""
    vendors = {v["address"]: v for v in Supplier.objects.filter(team_id=a.team).values()}
    originals, replies = group(documents)
    options = []
    for doc in originals:
        rate = assess(q, doc, vendors.get(doc["sender"]), a.at)
        assess_transfer(q, doc, rate, [])
        result = calculate(q, party, rate)
        options.append(
            {
                "filename": doc["filename"],
                "sender": doc["sender"],
                "required": bool(result["eligible"] or result["transfer_pending"]),
                **{
                    key: result[key]
                    for key in (
                        "code",
                        "supplier",
                        "sha",
                        "subject",
                        "received_at",
                        "terms",
                        "transfer",
                        "transfer_pending",
                        "issues",
                        "valid_before",
                        "days",
                        "per_kg",
                        "security",
                    )
                },
            }
        )
    missing = [dict(code=c["code"], sha=c["sha"]) for c in options if c["required"]]
    return options, missing, list(pending_supplements(q, linked, rates, replies))


def uncovered(a, q, party, documents):
    return assess_batch(a, q, party, documents)[1]


def rate_fields():
    names = "code supplier link link_version sha received_at subject scope currency per_kg security days lower upper factor valid_before issues applicable terms transfer transfer_sources reply_revision transfer_pending"
    labels = "方案 供应商 依据 依据版本 指纹 回价时间 主题 服务范围 币种 空运单价 安检费 预计天数 最低计费重 最高计费重 体积系数 截止前有效 核价障碍 满足初步计价条件 原始条款 中转核对 补证依据 补证修订 中转待核原因"
    units = {
        "per_kg": "USD/kg",
        "security": "USD",
        "days": "天",
        "lower": "kg",
        "upper": "kg",
        "factor": "cm³/kg",
    }
    return {k: Column(v, units.get(k, "")) for k, v in zip(names.split(), labels.split(), strict=True)}


def topic(rows):
    return Topic(
        "rates",
        "已有运价",
        "按本票已有回价逐项查适用性，保留不匹配和待核方案。",
        "compare",
        rate_fields(),
        COST,
        rows,
    )


class Decision(Edit):
    link: UUID


class Pick(Decision):
    draft: UUID | None = None
    draft_version: Version | None = None
    review: UUID | None = None
    review_version: Version | None = None


def chosen(a, uid):
    selected = Selection.objects.filter(team_id=a.team, inquiry=uid).first()
    return selected.facts.get("draft") if selected else None


def binding(q, party, rate):
    parts = [
        q["id"],
        q["basis"],
        q["boxes"],
        q["transfer_policy"],
        q["checks"].get("preference"),
        rate["transfer"],
        rate["transfer_sources"],
        rate["reply_revision"],
        q["gross_kg"],
        q["volume_cbm"],
        q["ready_at"],
        q["service"],
        q["customer_code"],
        party["version"],
        party["payer"],
        rate["link"],
        rate["link_version"],
        rate["sha"],
    ]
    return hashlib.sha256(
        json.dumps(parts, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def compare(a, q, party, docs):
    offers = available(a, q, docs)
    existing = {str(c.link): c for c in RateCheck.objects.filter(team_id=a.team, inquiry=q["id"])}
    selection = Selection.objects.filter(team_id=a.team, inquiry=q["id"]).first()
    rows = []
    for offer in offers:
        r = calculate(q, party, offer)
        sig = binding(q, party, r)
        prior = existing.get(r["link"])
        valid = r["eligible"] and bool(prior and prior.binding == sig)
        selected = valid and bool(selection and selection.binding == sig)
        rows.append(
            r
            | {
                "binding": sig,
                "checked": valid,
                "checked_by": prior.facts.get("checked_by") if valid else None,
                "selected": selected,
                "check_version": prior.version if prior else 0,
                "choice_version": selection.version if selection else 0,
            }
        )
    return rows


def billing(q, offer):
    """Explain only a price computed on this same authorized snapshot."""
    if not offer["eligible"]:
        return None
    gross, volume, factor = q["gross_kg"], q["volume_cbm"], offer["factor"]
    volume_kg, charged = weight_basis(gross, volume, factor)
    require(charged == offer["chargeable"], "计费依据已变，请重新核价。")
    return dict(
        gross=gross,
        volume=volume,
        factor=factor,
        volume_kg=str(volume_kg.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
        by_volume=volume_kg > Decimal(gross),
        charged=charged,
        per_kg=offer["per_kg"],
        lower=offer["lower"],
        upper=offer["upper"],
    )


def weight_impacts(a, q, party, docs, checks, prior, weight):
    """Read only. Expose amounts, never new bindings, usable checks or approvals."""
    old = q | {"basis": prior, "holds": []}
    changed = old | {"gross_kg": weight}
    by_link = {c["link"]: c for c in checks}
    # A rate or its supporting evidence may cover only the previous shipment.
    proposed = {r["link"]: r for r in available(a, changed, docs)}
    amounts = {}
    for rate in compare(a, old, party, docs):
        c = by_link.get(rate["link"])
        if (
            not c
            or not rate["checked"]
            or c["binding"] != rate["binding"]
            or c["version"] != rate["check_version"]
            or c["cost"] != rate["cost"]
        ):
            continue
        after = calculate(changed, party, proposed[rate["link"]])
        if after["eligible"]:
            amounts[c["link"]] = dict(
                charged=after["chargeable"],
                cost=after["cost"],
                delta=f"{Decimal(after['cost']) - Decimal(c['cost']):.2f}",
            )
    return amounts


def _plan(a, p, q, offer, model, identifier, kind, title, *, replace_checker=False):
    require(offer["eligible"], "缺少可用的完整回价。")
    old = model.objects.filter(team_id=a.team, **identifier).first()
    new_target = kind == "selection" and p.draft and old and old.facts.get("draft") != str(p.draft)
    require(
        not old or old.binding != offer["binding"] or new_target or replace_checker, "这份依据已处理。"
    )
    before = old.facts if old else {}
    version = old.version if old else 0
    data = {
        "id": q["id"],
        "reference": q["reference"],
        "version": q["version"],
        "basis": q["basis"],
        "transfer_policy": q["transfer_policy"],
        "requirement": q["checks"]["preference"]["link"],
        **{
            k: offer[k]
            for k in (
                "code",
                "supplier",
                "transfer",
                "transfer_sources",
                "reply_revision",
                "link",
                "link_version",
                "sha",
                "chargeable",
                "cost",
                "freight",
                "security",
                "valid_before",
                "binding",
                "check_version",
            )
        },
    }

    if kind == "rate_check":
        data["checked_by"] = a.name
        data["billing"] = billing(q, offer)
    if kind == "selection" and p.draft:
        data["draft"] = str(p.draft)

    def apply():
        record = old or model(team_id=a.team, inquiry=q["id"])
        record.link = p.link
        record.version = version + 1
        record.binding = offer["binding"]
        record.facts = data
        record.save()
        return [
            Change(
                kind,
                str(next(iter(identifier.values()))),
                record.version,
                before,
                data,
                offer["link"],
                p.reason,
            )
        ]

    return Plan(title, data | {"prior_version": version}, apply)


def check(a, p, q, offer):
    h = helpdesk.active(a).filter(inquiry=p.id).first()
    if h:
        require(
            h.job.state == "accepted" and h.job.owner_id == a.id and h.basis == q["basis"],
            "请当前协助人接手后核价。依据已变时须明确退回。",
        )
        helpdesk.assert_grant(a, h, offer)
    replace = bool(h and offer["checked"] and not helpdesk.confirmed(a, h, offer))
    plan = _plan(
        a,
        p,
        q,
        offer,
        RateCheck,
        {"link": p.link},
        "rate_check",
        "由本次接手人重新核价" if replace else "核实当前回价",
        replace_checker=replace,
    )
    if not h:
        return plan
    return Plan(plan.title, plan.impact | {"help": str(h.pk), "help_version": h.job.version}, plan.apply)


def select(a, p, q, offer):
    require(offer["checked"], "请先按当前要求核价。")
    return _plan(a, p, q, offer, Selection, {"inquiry": q["id"]}, "selection", "内部选用方案")


def comparison(rows):
    keys = "eligible chargeable freight cost binding checked selected check_version choice_version checked_by"
    labels = "可供核价 计费重 空运费 总成本 核价依据 已核价 当前选用 核价版本 决定版本 核价经办人"
    units = {"chargeable": "kg", "freight": "USD", "cost": "USD"}
    extra = {k: Column(v, units.get(k, "")) for k, v in zip(keys.split(), labels.split(), strict=True)}
    return Topic(
        "compare",
        "采购比选",
        "本票全量回价，按同范围可比总成本、时效和核价状态核实。",
        "compare",
        rate_fields() | extra,
        COST,
        rows,
        ("buy.check", "buy.select", "buy.request", "buy.respond"),
    )
