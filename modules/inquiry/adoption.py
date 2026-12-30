# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""One review vocabulary for manual and suggested values. Every choice retains its location."""

from datetime import datetime
from decimal import Decimal, InvalidOperation
import re
from typing import Literal
from uuid import UUID

from pydantic import Field, StrictBool

from core.contracts import Edit, Input, Text, Version, When, iso, require
from . import first, instructions, measurements, review


class Choice(Input):
    field: review.Key
    document: UUID
    source: Text
    value: Text
    mode: Literal["accept", "manual", "reject"]


class Decide(Edit):
    choices: list[Choice] = Field(min_length=1, max_length=20)


class Confirm(Edit):
    documents: list[UUID] = Field(min_length=1, max_length=32)
    choices: list[Choice] = Field(max_length=20)
    to: Version | None = None
    for_pricing: list[review.Key] = Field(default_factory=list, max_length=7)


class Unchanged(Edit):
    document: UUID


def chaser(doc, current):
    """A narrow exclusion check. An operator must still attest the complete text."""
    if (
        not doc.get("intact")
        or doc["sealed"]
        or doc["status"] != "pending"
        or doc["parts"]
        or not doc["excerpt"]
        or alerts(doc)
        or "amend" not in doc.get("party", {}).get("roles", [])
    ):
        return False
    body = {"body": doc["excerpt"], "subject": doc["subject"]}
    policy = instructions.instructions(body)
    candidates = options(doc)
    return (
        instructions.scope(current["reference"], body) == "active"
        and not any(policy.values())
        and not candidates
        and not review.changes_transfer(body, candidates)
        and not review.unresolved(body, candidates)
    )


class Reconcile(Edit):
    document: UUID
    duplicate: StrictBool


class Transfer(Edit):
    decision: Literal["offer", "accept", "decline"]
    to: Version | None = None


class Resolve(Edit):
    evidence: Text


class Wait(Edit):
    next_check: When


LABELS = {
    "route": "航线",
    "cargo": "品名",
    "boxes": "件数",
    "gross_kg": "毛重",
    "volume_cbm": "体积",
    "ready_at": "货好时间",
    "service": "服务范围",
    "preference": "客户要求",
}
OUTSIDE = re.compile(
    r"展品|回运|往返|同一设备|设备一致|序列号|整箱|海运|高柜|冷藏|危[险品]|温控|锂电|带电|"
    r"(?<!\d)(?:20|40)\s*['’]?\s*(?:hq|hc|gp|尺|英尺)|dangerous goods|reefer|return shipment",
    re.I,
)
READY = re.compile(
    r"(?<!\d)(20\d{2})[-/.年](\d{1,2})[-/.月](\d{1,2})日?\s*(?:T|上午)?\s*(\d{1,2}):(\d{2})"
)
ROUTE = re.compile(
    r"(?:(?<![A-Za-z])PVG(?![A-Za-z])|浦东)[^。；\n]{0,45}?(?:(?<![A-Za-z])FRA(?![A-Za-z])|法兰克福)",
    re.I,
)


def source_map(doc):
    if doc["sealed"]:
        return {}
    old = doc.get("historical_parts", [])
    texts = {x["key"]: x["text"] for x in doc["locations"] if x["part"] not in old}
    if doc["multiple"]:
        return {"body": doc["excerpt"]}
    return texts


def _amounts(doc):
    texts = source_map(doc)
    cells = {loc["key"]: loc["label"] for loc in doc["locations"] if "!" in loc["label"] and loc["part"]}
    return first.observe(texts, cells, doc.get("reference", ""))


def _stamp(text):
    m = READY.search(text)
    if m:
        try:
            return datetime(*map(int, m.groups())).isoformat(timespec="minutes") + ":00+08:00"
        except ValueError:
            pass
    return ""


PRICING_PAUSE = "客户暂停或变更了报价要求，需取得新依据"


def alerts(doc):
    if doc["sealed"]:
        return list(doc["issues"])
    sources = source_map(doc)
    text = "\n".join(sources.values())
    problems = list(doc["issues"])
    if OUTSIDE.search(text) or instructions.instructions({"body": text})["outside"]:
        problems.append("超出机场到机场空运普货范围，需另核服务和履约安排")
    if review.needs_clarification({"body": text}):
        problems.append(review.CLARIFICATION)
    if instructions.instructions({"body": text})["pause"]:
        problems.append(PRICING_PAUSE)
    if doc["category"] != "client":
        problems.append("请核实原始发件人和本次指令")
    if not doc.get("party") or "inquire" not in doc["party"].get("roles", []):
        problems.append("联系人当前无有效询价权限")
    if doc["amendment"] and "amend" not in doc.get("party", {}).get("roles", []):
        problems.append("联系人当前无有效更改权限")
    return list(dict.fromkeys(problems))


def options(doc):
    """Suggestions can be omitted. Never let a model miss erase a second observed quantity."""
    if doc["sealed"]:
        return []
    texts = source_map(doc)
    result = doc["reading"]["result"]
    offered = []
    for item in result.get("items", []):
        if item["source"] not in texts or item["value"] not in texts[item["source"]]:
            continue
        if item["field"] in measurements.MEASURES or item["field"] not in LABELS:
            continue
        if item["field"] == "ready_at":
            value = _stamp(texts[item["source"]])
            if not value:
                continue
            item = item | {"value": value}
        offered.append(item | {"model": True})
    for item in _amounts(doc):
        provided = any(
            all(m[k] == item[k] for k in ("field", "value", "source")) for m in result.get("items", [])
        )
        offered.append(item | {"model": provided})
    text = texts.get("body", "")
    for field, value, quote in [
        ("route", "PVG-FRA", ROUTE.search(text)),
        ("service", "机场到机场", re.search("机场[到至]机场|airport to airport", text, re.I)),
        ("ready_at", _stamp(text), READY.search(text)),
    ]:
        if value and quote and not any(x["field"] == field for x in offered):
            offered.append(
                dict(
                    field=field,
                    source="body",
                    value=value,
                    quote=quote[0],
                    offset=quote.start(),
                    prior=False,
                    model=False,
                )
            )
    return [o | {"document": doc["document"], "received_at": doc["received_at"]} for o in offered]


def identity(item):
    return tuple(item[k] for k in ("field", "document", "source", "value"))


def _equivalent(field, value):
    if field in measurements.MEASURES:
        try:
            return Decimal(value)
        except InvalidOperation:
            require(False, "请使用与原件单位相符的数字。")
    return value


def outstanding(doc, current, chosen):
    """Keep a field discrepancy distinct from an unknown instruction or an actual pause."""
    if not doc["excerpt"]:
        return ["pricing"]
    candidates = [x for x in options(doc) if not x["prior"]]
    fields = {
        x["field"]
        for x in candidates
        if x["field"] in current["missing"]
        or _equivalent(x["field"], x["value"]) != _equivalent(x["field"], current[x["field"]])
    }
    body = {"body": doc["excerpt"]}
    if review.changes_transfer(body, candidates):
        fields.add("preference")
    fields.difference_update(chosen)
    fields.update(review.unresolved(body, candidates))
    policy = instructions.instructions(body)
    if PRICING_PAUSE in doc["issues"] or policy["pause"]:
        fields.add("pricing")
    if not fields and not chosen:
        # A linked continuation is evidence, never authority. Do not make the later
        # letter its own blocker when the earlier one is still in the intake tray.
        resuming = policy["continue"] and any(
            "pricing" in h["fields"] and h["received_at"] < doc["received_at"] for h in current["holds"]
        )
        if not resuming:
            fields.add("pricing")
    return unsatisfied(fields, doc["received_at"], current["checks"])


def unsatisfied(fields, received_at, checks):
    """Only a strictly newer signed measurement settles an earlier quantity hold."""
    return sorted(
        key
        for key in fields
        if not (
            key in review.QUANTITIES
            and checks.get(key, {}).get("decision") in {"accepted", "corrected"}
            and checks[key]["received_at"] > received_at
        )
    )


def weight_warning(docs, gross):
    if gross is None:
        return ""
    evidence = []
    for position, doc in enumerate(docs, 1):
        if doc["sealed"] or doc["status"] not in ("linked", "pending"):
            continue
        labels = {v["key"]: v["label"] for v in doc["locations"]}
        for net, key in measurements.net_weights(source_map(doc)):
            evidence.append((doc["received_at"], net, position, labels[key]))
    if evidence:
        _, net, position, label = max(evidence)
        if net > Decimal(gross):
            return f"净重 {net} kg（{position:02} · {label}）大于毛重 {gross} kg，请核实同批货物的重量。"
    return ""


def assemble(docs, decisions):
    rejected = {identity(x) for x in decisions.get("rejected", [])}
    candidates, blocked, differences = [], [], {}
    available = [doc for doc in docs if doc["status"] == "pending" and not doc["sealed"]]
    for doc in available:
        blocked.extend(alerts(doc))
        candidates.extend(options(doc))
    for item in candidates:
        item["rejected"] = identity(item) in rejected
    suggestions = {}
    for field in LABELS:
        choices = [c for c in candidates if c["field"] == field and not c["prior"]]
        if not choices:
            continue
        current_at = max(c["received_at"] for c in choices)
        latest = [c for c in choices if c["received_at"] == current_at]
        if field in measurements.MEASURES and len({_equivalent(field, c["value"]) for c in choices}) > 1:
            unresolved = len({_equivalent(field, c["value"]) for c in latest}) > 1
            differences[field] = dict(unresolved=unresolved, candidates=choices)
            if unresolved:
                blocked.append(f"{LABELS[field]}有冲突，请有权联系人补充明确数值")
                continue
        live = [c for c in latest if not c["rejected"]]
        if live:
            suggestions[field] = next((c for c in live if c["source"] == "body"), live[0])
    for field, choice in decisions.get("accepted", {}).items():
        if choice["document"] in {doc["document"] for doc in available}:
            suggestions[field] = choice | {"reviewed": True}
    if issue := weight_warning(docs, suggestions.get("gross_kg", {}).get("value")):
        blocked.append(issue)
        suggestions.pop("gross_kg", None)
    return dict(
        options=candidates,
        suggestions=suggestions,
        differences=differences,
        issues=list(dict.fromkeys(blocked)),
        labels=LABELS,
        missing=[k for k in LABELS if k not in suggestions],
    )


def _validate_value(item, loc, doc, options, rejected):
    field, value = item["field"], item["value"]
    key = identity(item)
    match = next((c for c in options if identity(c) == key), None)
    if item["mode"] == "reject":
        require(match is not None, "只能退回真实存在的候选。")
        return match["quote"]
    require(key not in rejected, "该候选已被退回，需取得新的依据。")
    if item["mode"] == "accept":
        require(match and not match["prior"], "请核对候选及其原件位置。")
    if field in measurements.MEASURES:
        same = [
            c
            for c in options
            if c["field"] == field
            and c["document"] == item["document"]
            and c["source"] == item["source"]
            and not c["prior"]
            and _equivalent(field, c["value"]) == _equivalent(field, value)
        ]
        require(same, "数字、单位或用途与所选原件不一致，或已被更正。")
        require(not any(identity(c) in rejected for c in same), "不能再次使用已退回的候选。")
        return same[0]["quote"]
    if field == "route":
        require(value == "PVG-FRA" and ROUTE.search(loc), "请核实本线起运和到达机场。")
    if field == "service":
        require(
            value == "机场到机场" and instructions.instructions({"body": loc})["airport"],
            "原文未确认机场到机场。",
        )
    if field == "preference":
        require(
            value in loc and not first.INJECTION.search(value), "请原样保留客户要求，不能提高约束程度。"
        )
    if field == "ready_at":
        require(
            "货好" in loc or "备妥" in loc or re.search(r"ready|交货", loc, re.I),
            "请定位货好时点，不能用回复期限代替。",
        )
        try:
            at = datetime.fromisoformat(value)
        except ValueError:
            at = None
        require(at and at.tzinfo, "请明确货好日期、时间和时区。")
        stated = _stamp(loc)
        require(not stated or iso(at) == stated, "货好时间与所选原文不符。")
    if field == "cargo":
        require(
            value in loc or (item["mode"] == "manual" and not OUTSIDE.search(value)),
            "请在原件中定位品名，手工修改须说明原因。",
        )
    return match["quote"] if match else loc[:240]


def decide(docs, prior, choices, reason, actor):
    """A decision stays bound to exactly one scope, field, original and source position."""
    active = {x["document"]: x for x in docs if x["status"] == "pending" and not x["sealed"]}
    options = assemble(docs, prior)["options"]
    accepted = dict(prior.get("accepted", {}))
    rejected = list(prior.get("rejected", []))
    updated = set()
    for change in choices:
        item = change.model_dump(mode="json")
        doc = active.get(item["document"])
        require(doc and doc["intact"], "请核对待处理范围和原件。")
        loc = source_map(doc).get(change.source)
        require(loc, "请指定有效的本票原文位置。")
        quote = _validate_value(item, loc, doc, options, {identity(x) for x in rejected})
        stamp = item | dict(reason=reason, actor=actor, sha=doc["sha"], quote=quote)
        if change.mode == "reject":
            require(identity(item) not in {identity(x) for x in rejected}, "该候选已经退回。")
            rejected.append(stamp)
            if change.field in accepted and identity(accepted[change.field]) == identity(item):
                del accepted[change.field]
        else:
            require(change.field not in updated, "一个字段只能采用一个值。")
            updated.add(change.field)
            accepted[change.field] = stamp
    return prior | dict(accepted=accepted, rejected=rejected)


def verify(d, docs, decisions, selected, checked):
    pending = {doc["document"]: doc for doc in docs if doc["status"] == "pending" and not doc["sealed"]}
    require(selected and selected <= set(pending), "所选原件已处理或不在本次权限内。")
    require(
        d.reference and d.customer_code and d.job.purpose == "inquiry", "请先核实需求范围及发件权限。"
    )
    scope = [doc for pk, doc in pending.items() if pk in selected]
    if not d.inquiry_id:
        require(
            not any(doc["status"] == "possible_copy" or doc["sealed"] for doc in docs),
            "请先核实疑似转发和隔离原件。",
        )
        require(selected == set(pending), "首次登记须同时核对原信和全部补件。")
    for doc in scope:
        issues = alerts(doc)
        if d.inquiry_id and doc["intact"] and PRICING_PAUSE in issues:
            # The only exception is to *link* a pause. Nothing in it is adopted.
            require(
                not any(
                    key in checked and item["document"] == doc["document"]
                    for key, item in decisions.get("accepted", {}).items()
                ),
                "暂停指令仅可关联，请从新的明确依据另核实字段。",
            )
            issues.remove(PRICING_PAUSE)
        require(not issues, "、".join(issues))
        require(doc["party"]["customer_code"] == d.customer_code, "客户或联系人授权已变化。")
    draft = assemble(scope, decisions)
    errors = [item for item in draft["issues"] if not (d.inquiry_id and item == PRICING_PAUSE)]
    require(not errors, "、".join(errors))
    # Stored work survives between devices. Only fields explicitly included now may take effect.
    chosen = {
        k: v
        for k, v in decisions.get("accepted", {}).items()
        if k in checked and v["document"] in selected
    }
    if not d.inquiry_id:
        missing = [label for k, label in LABELS.items() if k not in chosen]
        require(not missing, "尚未确认" + "、".join(missing))
    active_options = [
        option
        for doc in docs
        if doc["status"] in {"linked", "pending"} and not doc["sealed"]
        for option in options(doc)
    ]
    for field, decision in chosen.items():
        original = pending[decision["document"]]
        require(decision["sha"] == original["sha"], "原件已变化。")
        if field == "gross_kg":
            issue = weight_warning(docs, decision["value"])
            require(not issue, issue)
        if field in measurements.MEASURES or field == "ready_at":
            newer = [
                v
                for v in active_options
                if v["field"] == field and not v["prior"] and v["received_at"] > original["received_at"]
            ]
            require(not newer, "已有更新的" + LABELS[field] + "依据，请重新核对。")
            simultaneous = [
                o
                for o in active_options
                if o["field"] == field
                and not o["prior"]
                and o["received_at"] == original["received_at"]
                and _equivalent(field, o["value"]) != _equivalent(field, decision["value"])
            ]
            require(not simultaneous, "同一时刻的依据有差异，请另核实。")
    return {k: v["value"] for k, v in chosen.items()}


def reuse(a, p, decisions, accepted, docs):
    fields = set(p.for_pricing)
    require(
        len(fields) == len(p.for_pricing) and fields <= accepted.keys() and "preference" not in fields,
        "请仅选择本人已采信的普通业务字段，中转要求须单独核实。",
    )
    evidence = []
    for key in p.for_pricing:
        choice = decisions["accepted"][key]
        doc = next(x for x in docs if x["document"] == choice["document"])
        text = source_map(doc).get(choice["source"])
        require(
            text
            and choice["actor"] == a.id
            and choice["sha"] == doc["sha"]
            and choice["reason"] == p.reason,
            "请以当前原文重新核实。",
        )
        if key == "cargo":
            require(choice["value"] in text, "手工命名与原文不一致，请单独核实。")
        if key == "ready_at":
            require(
                _stamp(text) == iso(datetime.fromisoformat(choice["value"])),
                "货好时间缺少确定依据，须另核。",
            )
        evidence.append(
            choice
            | dict(
                label=LABELS[key],
                purpose="本票询价条件核实",
                reviewer=a.name,
                unit={"boxes": "箱", "gross_kg": "kg", "volume_cbm": "m³", "ready_at": "上海时间"}.get(
                    key, ""
                ),
                source_version=doc["reading"]["version"],
            )
        )
    return evidence
