# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Authorization precedes the projection, filtering, grouping and export of any row."""

from typing import Any
from uuid import UUID
from pydantic import Field

from core.contracts import Input, allowed, iso, require
from modules.inquiry import api as inquiry
from modules.mailroom import api as mail
from modules.parties import api as parties
from . import buying, readmodels, inbox, tracking, decisions, sources
from modules.procurement import api as procurement
from modules.pricing import api as pricing

TOPICS = {
    t.name: t
    for t in (
        inquiry.TOPIC,
        sources.TOPIC,
        tracking.TOPIC,
        decisions.TOPIC,
        inbox.TOPIC,
        inbox.COVERAGE,
        mail.topic(readmodels.messages),
        parties.topic(readmodels.party),
        procurement.topic(readmodels.rates),
        procurement.comparison(buying.rows),
        pricing.topic(buying.drafts),
    )
}


def validate(topics, actions):
    for name, t in topics.items():
        if not t.roles or not t.fields or t.name != name:
            raise ValueError(f"invalid topic {name}")
        for op in t.actions:
            if op not in actions or not actions[op].roles <= t.roles:
                raise ValueError(f"invalid reference {name} -> {op}")
        for key, field in t.fields.items():
            if not field.label or (field.roles is not None and not field.roles <= t.roles):
                raise ValueError(f"invalid field {name}.{key}")
    for code, op in actions.items():
        if code != op.name or not op.rule or not issubclass(op.input, Input):
            raise ValueError(f"invalid action {code}")


def visible(a, name):
    t = TOPICS.get(name)
    allowed(t and a.role in t.roles)
    if name in {"intake", "coverage"} or (name == "work" and a.role == "finance"):
        allowed(mail.mailbox.configured(a))
    return t


def fields(a, t):
    return {key: f for key, f in t.fields.items() if f.roles is None or a.role in f.roles}


def available_to(a, op):
    from django.conf import settings

    if op.name in {"buy.check", "buy.select"} and a.role == "sales":
        return bool(procurement.office.self_grant(a))
    if op.name == "draft.save" and a.role == "buy":
        return (
            procurement.office.terms(a).full_price
            and procurement.office.granted(a, "price_for").filter(pk=a.id).exists()
        )
    if op.name == "cover.handle" and a.role == "ops":
        return procurement.cover.staff(a).filter(pk=a.id).exists()
    if op.name in {"buy.request", "cover.offer"} and settings.GX_WORK_PAUSED:
        return False
    if op.name == "draft.submit" and not procurement.reviews.accepting():
        return False
    return a.role in op.roles and (not op.name.startswith("intake.") or mail.mailbox.configured(a))


def catalog(a, actions):
    available = {
        code: {
            "label": op.title,
            "rule": op.rule,
            "parameters": op.input.model_json_schema(),
            "requires_preview": True,
            "requires_confirmation": True,
        }
        for code, op in actions.items()
        if available_to(a, op)
    }
    topics = {}
    for key, t in TOPICS.items():
        if (
            key in {"intake", "coverage"} or (key == "work" and a.role == "finance")
        ) and not mail.mailbox.configured(a):
            continue
        if a.role not in t.roles:
            continue
        topics[key] = {
            "label": t.title,
            "view": t.view,
            "meaning": t.meaning,
            "actions": [op for op in t.actions if op in available],
            "fields": {k: {"label": v.label, "unit": v.unit} for k, v in fields(a, t).items()},
        }
    return {
        "contract": "1.0",
        "at": iso(a.at),
        "team": a.team,
        "actions": available,
        "topics": topics,
        "sources": sources.catalog(a),
        "enabled": True,
        "availability": "仅表示当前有权发现，实际可办性由对象预览和最终执行复核。",
    }


class Lookup(Input):
    topic: str
    object: UUID | None = None
    fields: list[str] | None = None
    where: dict[str, Any] = {}
    targets: list[UUID] | None = Field(default=None, min_length=1, max_length=12)
    group: str | None = None
    limit: int | None = Field(default=None, strict=True, ge=1, le=200)


def quote_snapshot(a, uid, prices):
    """Reuse rows only inside this request. Run all four through the normal field filters."""
    for name in ("inquiry", "mail", "compare", "drafts"):
        visible(a, name)
    q, docs, rates, drafts = prices(a, str(uid))

    def rows(topic, source):
        return _query(a, Lookup(topic=topic, object=uid), source)["rows"]

    return (
        rows("inquiry", [q])[0],
        rows("mail", readmodels.with_notices(q["reference"], docs)),
        rows("compare", rates),
        rows("drafts", drafts),
    )


def query(a, body):
    return _query(a, Lookup.model_validate(body))


def _query(a, request, source=None):
    t = visible(a, request.topic)
    permitted = fields(a, t)
    projection = list(permitted) if request.fields is None else request.fields
    require(projection and len(set(projection)) == len(projection), "请给出不重复的查询列。")
    keys = set(projection) | set(request.where)
    if request.group is not None:
        keys.add(request.group)
    allowed(keys <= set(permitted))
    if request.targets is not None:
        require(t.name == "evidence" and "source" in request.where, "请指定本次核对使用的判断来源。")
    if source is None and t.name == "evidence" and "source" in request.where:
        key = request.where["source"]
        require(isinstance(key, str) and key)
        source = sources.rows(a, request.object, key, targets=request.targets)
    rows = t.rows(a, request.object) if source is None else source
    result = []
    groups = {}
    missing = {k: 0 for k in projection}
    for row in rows:
        require(set(row) <= set(t.fields) and set(permitted) <= set(row), "读模型与目录不一致。")
        if any(row[key] != v for key, v in request.where.items()):
            continue
        if request.group is not None:
            value = row[request.group]
            require(not isinstance(value, (list, dict)), "此列不支持分组。")
            groups[value] = groups.get(value, 0) + 1
        for k in projection:
            if row[k] is None or row[k] == "":
                missing[k] += 1
        result.append({k: row[k] for k in projection})
    return {
        "topic": t.name,
        "team": a.team,
        "at": iso(a.at),
        "rows": result[: request.limit],
        "total": len(result),
        "conditions": request.model_dump(mode="json"),
        "complete": request.limit is None or len(result) <= request.limit,
        "extent": "总数按本人可见范围计算。返回记录是否截取，和业务证明是否完整、是否交齐分别核对。",
        "missing": missing,
        "groups": [{"value": k, "count": v} for k, v in groups.items()],
        "meaning": t.meaning,
    }
