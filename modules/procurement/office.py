# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Small-office choices. Only one explicitly supported buying method, no rule interpreter."""

from decimal import Decimal
from typing import Literal

from pydantic import Field
from core import access
from core.contracts import Change, Edit, LEAD, PROCURE, Plan, SALES, SELL, allowed, found, require
from core.work import choose
from .domain import ordinary
from .models import Method, OfficeTerms, RateHelp

MEANING = "check.ordinary-air-export.v1"


def terms(a):
    return OfficeTerms.objects.filter(team_id=a.team).first() or OfficeTerms(team_id=a.team)


def granted(a, code):
    return access.granted(a.team, "procurement", "ratehelp", code)


def self_grant(a):
    if a.role == SALES and terms(a).self_buy:
        return (
            granted(a, "self_buy").filter(pk=a.id, role=SALES).values_list("grant_id", flat=True).first()
        )
    return None


def authorized_buyers(a, *, full=None):
    if full is None:
        full = terms(a).full_price
    people = granted(a, "price_for") if full else access.active(a.team)
    return people.filter(role__in=PROCURE).exclude(pk=a.id).order_by("pk")


def rule(a, draft):
    t = terms(a)
    if t.threshold is None:
        return {}
    return dict(
        threshold=str(t.threshold),
        supervisor=t.supervisor_id,
        required=Decimal(draft["profit"]) < t.threshold,
        shortfall=str(max(t.threshold - Decimal(draft["profit"]), Decimal("0.00"))),
    )


def reviewers(a, draft, qualified):
    policy = rule(a, draft)
    if policy.get("required"):
        return qualified.filter(pk=policy["supervisor"], role=LEAD)
    return qualified


class Remember(Edit):
    revision: int = Field(strict=True, ge=0)
    choice: Literal["keep", "stop"]
    maximum: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=3)


def eligible(q):
    # Current public service contains just this airport pair and ordinary paper products.
    return (
        ordinary(q)
        and q["route"] == "PVG-FRA"
        and q["service"] == "机场到机场"
        and not q["holds"]
        and not q["missing"]
        and not q["pending_id"]
        and q["transfer_policy"] != "no_transfer"
    )


def own(a):
    return Method.objects.filter(team_id=a.team, actor_id=a.id).select_related("person", "source__job")


def source(a, job):
    return found(
        RateHelp.objects.select_related("job__owner")
        .filter(job_id=job, job__team_id=a.team, job__state="done", requester_id=a.id)
        .first()
    )


def can_learn(a, h, q):
    return bool(
        q["owner_id"] == a.id
        and h.inquiry
        and h.checks
        and h.scope.get("free_choice") == h.job.owner_id
        and h.scope.get("customer") == q["customer_code"]
        and h.scope.get("ordinary")
        and not h.scope.get("fixed")
        and not h.scope.get("cover")
        and not h.scope.get("proposal")
        and h.scope.get("recipient_id") == a.id
    )


def data(m):
    return dict(
        person=m.person.name,
        to=m.person_id,
        customer=m.customer,
        meaning=m.meaning,
        maximum=str(m.maximum) if m.maximum is not None else None,
        version=m.version,
        source=str(m.source_id),
        active=m.enabled,
    )


def remember(a, p, q, h):
    allowed(h.requester_id == a.id)
    require(h.job.version == p.version, "原交回版本已变。")
    prior = own(a).filter(customer=q["customer_code"]).first()
    require(p.revision == (prior.version if prior else 0), "办理约定已更新，请先核对。")
    before = data(prior) if prior else {}
    enabled = p.choice == "keep"
    if enabled:
        require(
            can_learn(a, h, q) and authorized_buyers(a).filter(pk=h.job.owner_id).exists(),
            "仅可参考本人自由选择、已实际交回且仍具资格的普通核价。",
        )
    else:
        require(prior and prior.enabled and prior.source_id == h.pk, "请核对要停用的方法。")
    obj = prior or Method(team_id=a.team, actor_id=a.id, customer=q["customer_code"])
    if enabled:
        obj.source = h
        obj.person = h.job.owner
        obj.maximum = p.maximum
        obj.meaning = MEANING
    obj.enabled = enabled
    obj.version = p.revision + 1
    after = data(obj)
    maximum = f"、毛重不超过 {p.maximum} kg" if p.maximum else ""
    effect = f"{q['customer']}普通空运出口{maximum}优先请{h.job.owner.name}核价。仅建议，逐票确认。"

    def apply():
        obj.save()
        return [Change("method", str(obj.pk), obj.version, before, after, str(h.pk), p.reason)]

    return Plan(
        "保存我的分工建议" if enabled else "停用我的分工建议",
        dict(
            before=before,
            after=after,
            reference=h.scope["reference"],
            previous=h.job.owner.name,
            hit=effect if enabled else "下次不再建议",
            miss="换客户、禁止中转、资料未核或同事不在岗不套用。",
            effect="不转交本票，不代签，不复制费用和原文。",
        ),
        apply,
    )


def suggestions(a, q, *, explicit=None):
    if a.role not in SELL or q["owner_id"] != a.id:
        return None
    t = terms(a)
    people = list(authorized_buyers(a, full=t.full_price).values("id", "name", "role"))
    m = own(a).filter(customer=q["customer_code"]).first()
    matches = bool(
        m
        and m.enabled
        and m.meaning == MEANING
        and not t.full_price
        and eligible(q)
        and (m.maximum is None or Decimal(q["gross_kg"]) <= m.maximum)
    )
    ids = {x["id"] for x in people}
    suggested = choose(
        ids,
        explicit=explicit,
        preferred=[m.person_id] if matches else (),
        unknown=explicit is None and not matches,
    )
    historic = (
        RateHelp.objects.select_related("job")
        .filter(job__team_id=a.team, inquiry=q["id"], job__state="done", requester_id=a.id)
        .order_by("-job__opened_at")
    )
    example = next((h for h in historic if can_learn(a, h, q) and h.job.owner_id in ids), None)
    return dict(
        suggested=suggested,
        people=people,
        saved=data(m) if m else None,
        source_version=m.source.job.version if m else None,
        full_price=t.full_price,
        example=dict(id=str(example.pk), version=example.job.version, to=example.job.owner_id)
        if example
        else None,
        self_buy=bool(self_grant(a)) and not t.full_price and t.threshold is None,
        scope="普通空运出口 · 机场到机场 · 非禁止中转",
    )
