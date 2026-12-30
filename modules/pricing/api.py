# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import Field

from core.contracts import (
    COST,
    LEAD,
    Change,
    Column,
    Edit,
    Input,
    Plan,
    Topic,
    When,
    Version,
    allowed,
    found,
    iso,
    require,
)
from .domain import snapshot, trial as trial
from .models import Draft


class Opened(Input):
    revision: int = Field(ge=0, strict=True)
    basis: str = Field(min_length=64, max_length=64)


class Save(Edit):
    link: UUID
    sale: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    valid_before: When
    edit_revision: Version | None = None
    opened: Opened | None = None


def _set(a, uid):
    allowed(a.role in COST)
    return Draft.objects.filter(team_id=a.team, inquiry=uid)


def _value(d):
    return {
        "id": str(d.id),
        "inquiry": str(d.inquiry),
        "link": str(d.link),
        "sequence": d.sequence,
        "version": d.version,
        "picked_at": iso(d.picked_at),
        "picked_by": d.picked_by_id,
        "transfer_policy": None,
        "transfer": None,
        "requirement": None,
        "transfer_sources": [],
        **{k: v for k, v in d.snapshot.items() if k not in ("owner_id", "commission")},
    }


def existing(a, uid):
    return found(Draft.objects.filter(team_id=a.team, pk=uid).first()).inquiry


def current(d, q, offer, at):
    return bool(
        offer
        and offer["eligible"]
        and offer["checked"]
        and d.snapshot["binding"] == offer["binding"]
        and d.snapshot["check_version"] == offer["check_version"]
        and q["owner_id"] == d.snapshot.get("owner_id")
        and q["owner"] == d.snapshot["owner"]
        and at < datetime.fromisoformat(d.snapshot["valid_before"])
    )


def rows(a, q, rates, chosen):
    lookup = {r["link"]: r for r in rates}
    result = []
    latest = set()
    for d in _set(a, q["id"]).order_by("-created_at", "-sequence", "id"):
        offer = lookup.get(str(d.link))
        valid = d.link not in latest and current(d, q, offer, a.at)
        latest.add(d.link)
        result.append(
            _value(d)
            | {"current": valid, "selected": bool(valid and offer["selected"] and chosen == str(d.pk))}
        )
    return result


def commissioned(a, uid, commission):
    """Identify only the drafts made under this precise accepted assignment."""
    return {str(d.id) for d in _set(a, uid).filter(snapshot__commission=commission)}


def delivery(a, p, q, rates, commission):
    d = found(_set(a, q["id"]).filter(pk=p.draft, version=p.draft_version).first())
    offer = next((r for r in rates if r["link"] == str(d.link)), None)
    require(
        current(d, q, offer, a.at)
        and d.snapshot.get("commission") == commission
        and not _set(a, q["id"]).filter(link=d.link, sequence__gt=d.sequence).exists(),
        "本次受托的稿件、依据或版本已变。",
    )
    return dict(
        draft=str(d.pk),
        version=d.version,
        link=str(d.link),
        sale=d.snapshot["sale"],
        cost=d.snapshot["cost"],
        sequence=d.sequence,
    )


def save(a, p, q, party, offer, *, commission=None):
    allowed(commission or a.role == LEAD or a.id == q["owner_id"])
    require(offer["checked"] and offer["eligible"], "请先按当前回价核价。")
    require(
        a.at < p.valid_before <= datetime.fromisoformat(offer["valid_before"]),
        "草稿有效期须在当前时刻之后且不得超过采购有效期。",
    )
    prior = _set(a, p.id).filter(link=p.link).order_by("-sequence").first()
    version = prior.sequence + 1 if prior else 1
    data = snapshot(a, q, party, offer, p, prior.snapshot if prior else None)

    data["owner_id"] = q["owner_id"]
    if commission:
        data["commission"] = commission

    def apply():
        draft = Draft.objects.create(
            team_id=a.team, inquiry=p.id, link=p.link, sequence=version, snapshot=data
        )
        return [Change("draft", str(draft.id), 1, {}, _value(draft), offer["link"], p.reason)]

    return Plan(
        "保存内部草稿",
        {
            "reference": q["reference"],
            "code": offer["code"],
            "sequence": version,
            "gross_kg": data["gross_kg"],
            "chargeable": data["chargeable"],
            "rate_until": data["rate_until"],
            "prior_sale": prior.snapshot["sale"] if prior else None,
            "binding": offer["binding"],
            "transfer_policy": data["transfer_policy"],
            "transfer": data["transfer"],
            "transfer_sources": data["transfer_sources"],
            "sale": data["sale"],
            "cost": data["cost"],
            "profit": data["profit"],
            "check_version": offer["check_version"],
            "valid_before": data["valid_before"],
            "pending": data["pending"],
            "customer_text": data["customer_text"],
            "delta": data["delta"],
        },
        apply,
    )


def choose(a, p, q, offer):
    draft = found(_set(a, p.id).filter(pk=p.draft).first())
    require(draft.link == p.link and draft.version == p.draft_version, "目标草稿与当前版本或方案不符。")
    require(
        current(draft, q, offer, a.at)
        and not _set(a, p.id).filter(link=p.link, sequence__gt=draft.sequence).exists(),
        "草稿依据已过期。",
    )
    before = _value(draft)

    def apply():
        draft.picked_by_id = a.id
        draft.picked_at = a.at
        draft.version += 1
        draft.save(update_fields=["version", "picked_at", "picked_by"])
        return [
            Change("draft", str(draft.pk), draft.version, before, _value(draft), offer["link"], p.reason)
        ]

    return Plan(
        "只标记所选草稿",
        {
            "draft": str(draft.pk),
            "draft_version": draft.version,
            "sequence": draft.sequence,
            "sale": draft.snapshot["sale"],
        },
        apply,
    )


def topic(provider):
    keys = (
        "id inquiry link sequence version picked_at picked_by reference client owner prepared_by payer "
        "agreement version_basis created gross_kg volume_cbm currency code days binding source_sha link_version "
        "check_version rate_until valid_before chargeable per_kg freight security cost sale profit margin_pct "
        "pending customer_text delta current selected transfer_policy requirement transfer transfer_sources"
    )
    labels = (
        "草稿标识 询价 原件 草稿版 变更版 选用时间 选用人 客户参考 客户 主责 制作人 付款方 约定版 要求版 制作时刻 "
        "毛重 体积 币种 方案 时效 依据 指纹 原件版 核价版 采购有效期 草稿有效期 计费重 单价 运费 安检费 成本 售价 预计毛利 预计毛利率 "
        "待核 客户版 差异 当前有效 当前选用 中转条件 要求依据 中转核对 补证依据"
    )
    units = {
        "gross_kg": "kg",
        "volume_cbm": "m³",
        "chargeable": "kg",
        "days": "天",
        "per_kg": "USD/kg",
        "margin_pct": "%",
    }
    units.update({k: "USD" for k in ["cost", "profit", "freight", "security", "sale"]})
    return Topic(
        "drafts",
        "内部草稿",
        "按方案保留各版内部售价、采购依据与当前可用性，仅供校对。",
        "drafts",
        {k: Column(v, units.get(k, "")) for k, v in zip(keys.split(), labels.split(), strict=True)},
        COST,
        provider,
        ("draft.save", "buy.select"),
    )
