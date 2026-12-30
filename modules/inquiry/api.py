# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Public application operations and the inquiry read model."""

from decimal import Decimal
from typing import Annotated, Literal

from django.db.models import Q
from pydantic import Field, StrictInt

from core import jobs
from core.access import colleague
from core.contracts import (
    Action,
    Actor,
    Change,
    Code,
    Edit,
    FOLLOW,
    Input,
    LEAD,
    Plan,
    Text,
    Version,
    When,
    allowed,
    found,
    iso,
    require,
)
from core.contracts import Column, Topic, READ
from .models import Inquiry
from . import demands as demands, first as first, adoption as adoption
from . import instructions, review, sources as _sources
from .review import Verify as Verify, Reply as Reply
from datetime import datetime

Weight = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=3)]
Volume = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=4)]


class Register(Input):
    reference: Code
    customer_code: Code
    customer: Text
    contact: Text
    cargo: Text
    boxes: Annotated[StrictInt, Field(ge=1, le=999999)]
    gross_kg: Weight
    volume_cbm: Volume
    received_at: When
    due_at: When
    ready_at: When
    route: Literal["PVG-FRA"]
    service: Literal["机场到机场"]
    preference: Text
    source: Text
    to: Version | None = None


class Assign(Edit):
    to: Version


class Correct(Edit):
    gross_kg: Weight
    source: Text


def _set(a):
    return Inquiry.objects.filter(team_id=a.team).select_related("owner", "pending")


def _one(a, pk):
    return found(_set(a).filter(pk=pk).first())


def snapshot(q):
    return {
        "id": str(q.pk),
        "version": q.version,
        "basis": q.basis,
        "reference": q.reference,
        "customer_code": q.customer_code,
        "customer": q.customer,
        "contact": q.contact,
        "route": q.route,
        "service": q.service,
        "cargo": q.cargo,
        "boxes": q.boxes,
        "gross_kg": f"{q.gross_kg:.3f}",
        "volume_cbm": f"{q.volume_cbm:.4f}",
        "ready_at": iso(q.ready_at),
        "received_at": iso(q.received_at),
        "registered_at": iso(q.registered_at),
        "due_at": iso(q.due_at),
        "preference": q.preference,
        "transfer_policy": q.checks.get("preference", {}).get("transfer_policy"),
        "source": q.source,
        "owner_id": q.owner_id,
        "owner": q.owner.name,
        "holds": q.holds,
        "checks": q.checks,
        "missing": review.missing(q.checks),
        "replied_at": iso(q.replied_at),
        "reply_link": str(q.reply_link) if q.reply_link else None,
        "response_minutes": review.elapsed(q),
        "promise_due": iso(q.promise_due),
        "pending_id": q.pending_id,
        "pending": q.pending.name if q.pending_id else None,
    }


def read(a, pk):
    return snapshot(_one(a, pk))


def all_rows(a):
    return [snapshot(q) for q in _set(a).order_by("due_at", "id")]


def register(a: Actor, p: Register):
    p.reference = p.reference.upper()
    p.customer_code = p.customer_code.upper()
    require(p.received_at <= a.at, "原始来件时间不能晚于本次登记。")
    require(p.due_at > p.received_at, "回复期限应晚于收件。")
    require(
        not _set(a).filter(reference=p.reference, customer_code=p.customer_code).exists(),
        "本机构已登记这份客户参考，请打开原询价。",
    )
    owner = colleague(a, a.id)
    pending = colleague(a, p.to) if p.to else None
    require(p.to != a.id, "不能向当前主责重复派发。")
    q = Inquiry(
        team_id=a.team, owner=owner, pending=pending, registered_at=a.at, **p.model_dump(exclude={"to"})
    )

    def apply():
        q.save(force_insert=True)
        return [Change("inquiry", str(q.id), 1, {}, snapshot(q), p.source, "登记询价", p.received_at)]

    # New identifiers are allocated on commit and carry no authority in a preview.
    return Plan(
        "登记询价",
        {
            k: v
            for k, v in snapshot(q).items()
            if k
            not in (
                "id",
                "registered_at",
                "checks",
                "missing",
                "replied_at",
                "reply_link",
                "response_minutes",
                "promise_due",
            )
        },
        apply,
    )


def _edited(a, p):
    q = _one(a, p.id)
    require(q.version == p.version)
    return q


def _update(q, reason, source, **fields):
    before = snapshot(q)

    def apply():
        q.version += 1
        for k, v in fields.items():
            setattr(q, k, v)
        q.save(update_fields=["version", *fields])
        return [Change("inquiry", str(q.pk), q.version, before, snapshot(q), source, reason)]

    return apply


def _basis(q):
    return {
        "id": str(q.pk),
        "reference": q.reference,
        "version": q.version,
        "owner": q.owner.name,
        "due_at": iso(q.due_at),
    }


def assign(a, p):
    q = _edited(a, p)
    allowed(a.id == q.owner_id or a.role == LEAD)
    to = colleague(a, p.to)
    require(to.id not in (q.owner_id, q.pending_id), "请选择另一位有权接手人。")
    return Plan(
        "派发待接", _basis(q) | {"pending": to.name}, _update(q, p.reason, "内部派发", pending=to)
    )


def handover(a, p, take):
    q = _edited(a, p)
    allowed(q.pending_id == a.id)
    step = jobs.transition(a, q, "accept" if take else "decline", q.owner_id)
    owner = colleague(a, step.owner)
    return Plan(
        "接手确认" if take else "退回待接",
        _basis(q) | {"next_owner": owner.name},
        _update(q, p.reason, "明确接手" if take else "退回", owner=owner, pending=None),
    )


def correct(a, p):
    q = _edited(a, p)
    allowed(q.owner_id == a.id or a.role == LEAD)
    require(p.gross_kg != q.gross_kg, "与现有毛重相同。")
    return Plan(
        "更正毛重",
        _basis(q) | {"from_kg": str(q.gross_kg), "to_kg": str(p.gross_kg), "source": p.source},
        _update(
            q,
            p.reason,
            p.source,
            gross_kg=p.gross_kg,
            basis=q.basis + 1,
            checks={k: v for k, v in q.checks.items() if k != "gross_kg"},
        ),
    )


def replace_person(a, member, substitute, reason):
    rows = _set(a).filter(Q(owner_id=member) | Q(pending_id=member)).order_by("pk")
    sub = colleague(a, substitute) if rows.exists() else None
    impacts = []
    edits = []
    for q in rows:
        owner = sub if q.owner_id == member else q.owner
        pending = None if q.pending_id in (member, owner.id) else q.pending
        impacts.append(_basis(q) | {"next_owner": owner.name})
        edits.append(_update(q, reason, "主管停权同步交接", owner=owner, pending=pending))
    return Plan("停权替补", {"inquiries": impacts}, lambda: [c for edit in edits for c in edit()])


ACTIONS = (
    Action("inquiry.register", "登记询价", FOLLOW, Register, register, "本机构同客户参考只能登记一次。"),
    Action("inquiry.assign", "派发", FOLLOW, Assign, assign, "接手前由原人负责。"),
    Action(
        "inquiry.accept", "接手", FOLLOW, Edit, lambda a, p: handover(a, p, True), "只有被指派人能接收。"
    ),
    Action(
        "inquiry.decline", "退回", FOLLOW, Edit, lambda a, p: handover(a, p, False), "退回不转移责任。"
    ),
    Action(
        "inquiry.correct", "更正毛重", FOLLOW, Correct, correct, "主责或主管说明更正依据，保留历史。"
    ),
)


def published():
    units = {"gross_kg": "kg", "volume_cbm": "m³", "boxes": "箱"}
    columns = {
        key: Column(str(Inquiry._meta.get_field(key).verbose_name), units.get(key, ""))
        for key in Register.model_fields
        if key != "to"
    }
    labels = {
        "id": "询价标识",
        "basis": "要求版本",
        "holds": "待确认变更",
        "checks": "人工核实",
        "transfer_policy": "中转条件",
        "missing": "尚未核实",
        "replied_at": "首次实质回复",
        "reply_link": "回复依据",
        "response_minutes": "回复耗时",
        "promise_due": "反馈承诺",
        "version": "业务版本",
        "owner": "主责",
        "owner_id": "主责标识",
        "pending": "待接手",
        "pending_id": "待接手人标识",
        "registered_at": "登记时刻",
    }
    return columns | {k: Column(v) for k, v in labels.items()}


TOPIC = Topic(
    "inquiry",
    "客户询价",
    "本机构独立需求，按客户编号和参考号登记，时区为上海。",
    "summary",
    published(),
    READ,
    lambda a, pk: [read(a, pk)] if pk else all_rows(a),
    tuple(op.name for op in ACTIONS) + ("inquiry.verify", "inquiry.reply"),
)


def extraction():
    return _sources.extract_skill()


def evidence(doc):
    return _sources.sources(doc)


def anchor(proposals, texts):
    return _sources.verify(proposals, texts)


def verify(a, p, doc, docs, *, amendment):
    q = _edited(a, p)
    allowed(q.owner_id == a.id or a.role == LEAD)
    data = {k: getattr(q, k) for k in Register.model_fields if k != "to"}
    projected = Register.model_validate(data | p.patch).model_dump()
    patch = {k: projected[k] for k in p.patch}
    require(not any(h.get("intake") for h in q.holds), "先在主动收件中核清补件归属。")
    checked = review.decisions(a, q, p, doc, patch, docs, amendment=amendment)
    holds = []
    clarification = p.transfer_policy == "clarify"
    accepted = set(p.accept)
    if clarification:
        # Capture what the customer said without promoting it to an operative condition.
        patch.pop("preference", None)
        accepted.discard("preference")
    for issue in q.holds:
        keys = [k for k in issue["fields"] if not (p.resume_pricing and k == "pricing")]
        if issue["link"] == doc["id"]:
            keys = [k for k in keys if k not in accepted]
            if clarification:
                issue = instructions.remaining(issue, keys, preference=review.CLARIFICATION)
        elif issue["received_at"] == doc["received_at"]:
            # check_quantities has already ruled out contradictory peer evidence.
            keys = [k for k in keys if k not in accepted or k not in review.QUANTITIES]
        else:
            keys = adoption.unsatisfied(keys, issue["received_at"], {k: checked[k] for k in accepted})
            require(not set(keys).intersection(p.accept), "请先按客户新来件核实变化。")
        if keys:
            holds.append(instructions.remaining(issue, keys))
    impact = _basis(q) | {
        "filename": doc["filename"],
        "amendment_version": amendment,
        "sha": doc["sha"],
        "accept": [k for k in p.accept if k in accepted],
        "reject": p.reject,
        "before": {k: snapshot(q)[k] for k in patch},
        "patch": {k: p.patch[k] for k in patch},
        "transfer_policy": checked.get("preference", {}).get("transfer_policy"),
        "missing": review.missing(checked),
        "resolution": p.resolution,
        "link_version": doc["version"],
    }
    if p.resume_pricing:
        impact["resume_pricing"] = True
    if accepted:
        impact["adopted"] = {k: checked[k]["value"] for k in p.accept if k in accepted}
    if "preference" in accepted or clarification:
        impact["excerpt"] = checked["preference"]["excerpt"]
    if clarification:
        impact["clarification"] = review.CLARIFICATION
    return Plan(
        "记录原话，待客户澄清" if clarification else "逐项核实",
        impact,
        _update(q, p.reason, doc["id"], checks=checked, holds=holds, basis=q.basis + 1, **patch),
    )


def reply(a, p, doc):
    q = _edited(a, p)
    allowed(q.owner_id == a.id or a.role == LEAD)
    require(not q.replied_at, "此前已有实质回复记录。")
    require(doc["category"] == "reply" and review.same_reference(q, doc), "请关联本票历史实质回复。")
    when = datetime.fromisoformat(doc["received_at"])
    require(q.received_at <= when <= a.at and p.promise_due > when, "请核对回复及后续反馈时间。")
    return Plan(
        "登记历史回复",
        _basis(q)
        | {
            "replied_at": iso(when),
            "filename": doc["filename"],
            "promise_due": iso(p.promise_due),
            "link_version": doc["version"],
        },
        _update(q, p.reason, doc["id"], replied_at=when, reply_link=p.link, promise_due=p.promise_due),
    )


def observations(doc):
    return _sources.observed(evidence(doc))


def thread_notice(reference, doc):
    notice = doc["thread_notice"]
    if doc["category"] == "client" and instructions.scope(reference, doc) != "active":
        notice += "客户原话未明确要求变更本票，请核对本次归属。"
    return notice


def change_received(a, uid, doc):
    q = _one(a, uid)
    target = instructions.scope(q.reference, doc)
    if target == "unrelated":
        return []
    numbers = observations(doc)
    diffs = {h["field"] for h in numbers if Decimal(h["value"]) != getattr(q, h["field"])}
    open_fields = review.unresolved(doc, numbers)
    pending = {key for h in q.holds for key in h["fields"]}
    diffs.update(open_fields | ({n["field"] for n in numbers} & pending))
    if review.changes_transfer(doc, numbers):
        diffs.add("preference")
    policy = instructions.instructions(doc)
    if policy["outside"] or (policy["airport"] and "service" in pending):
        diffs.add("service")
    if policy["pause"] or target == "ambiguous":
        diffs.add("pricing")
    # Unknown instructions must not be treated as positive evidence for another field.
    if not diffs and not numbers and not policy["continue"] and not policy["airport"]:
        diffs.add("pricing")
    # Keep a late attachment as evidence without reopening a newer check or hold.
    latest = {key: v.get("received_at", "") for key, v in q.checks.items()}
    for hold in q.holds:
        for key in hold["fields"]:
            latest[key] = max(latest.get(key, ""), hold.get("received_at", ""))
    diffs = {key for key in diffs if latest.get(key, "") <= doc["received_at"]}
    if not diffs:
        return []
    issue = {
        "link": doc["id"],
        "source": doc["sha"],
        "filename": doc["filename"],
        "at": iso(a.at),
        "observations": numbers,
        "received_at": doc["received_at"],
    }
    notes = {}
    if "pricing" in diffs:
        notes["pricing"] = (
            "来件涉及多票或缺少明确归属，请核对本票原件。"
            if target == "ambiguous"
            else "客户要求暂停核价，请取得明确恢复核价的来件。"
            if policy["pause"]
            else "客户指令待核，请取得明确恢复核价的来件。"
        )
    if "service" in diffs and policy["outside"]:
        notes["service"] = "服务范围超出机场到机场，不能使用原回价。"
        if policy["delivery"]:
            notes["service"] += "请向客户核实送仓地址、收货时间和交付条件，另核费用。"
    for field in open_fields & diffs:
        notes[field] = "请向有权更改的客户联系人取得明确数量，再逐项核实。"
    if "preference" in diffs and review.needs_clarification(doc):
        notes["preference"] = review.CLARIFICATION
    issue = instructions.remaining(issue, sorted(diffs), **notes)
    # Keep every historic hold in events. A newer source supersedes only overlapping pending fields.
    remaining = [
        h
        if h["received_at"] == doc["received_at"]
        else instructions.remaining(h, [key for key in h["fields"] if key not in diffs])
        for h in q.holds
    ]
    return _update(
        q,
        "客户补件，旧依据暂停",
        doc["id"],
        holds=[h for h in remaining if h["fields"]] + [issue],
        basis=q.basis + 1,
        checks={k: v for k, v in q.checks.items() if k not in diffs},
    )()


def remove_basis(a, uid, link, reason):
    q = _one(a, uid)
    checks = {k: v for k, v in q.checks.items() if v["link"] != link}
    holds = [h for h in q.holds if h["link"] != link]
    if q.checks.get("pricing", {}).get("link") == link:
        holds.extend(q.checks["pricing"]["prior_holds"])
    fields = {}
    if str(q.reply_link) == link:
        fields.update(reply_link=None, replied_at=None)
    if checks != q.checks or holds != q.holds:
        fields.update(checks=checks, holds=holds, basis=q.basis + 1)
    return _update(q, reason, link, **fields)() if fields else []


def pause_for_mail(a, q, document, text, arrived):
    """A potentially material change may suspend a decision. It cannot replace it."""
    if instructions.scope(q.reference, {"body": text, "subject": q.reference}) != "active":
        return []
    issue = dict(
        link=document,
        source=document,
        filename="待核补件",
        prior_basis=q.basis,
        owner_id=q.owner_id,
        paused_version=q.version + 1,
        intake=True,
        at=iso(a.at),
        received_at=iso(arrived),
        observations=[],
        fields=["pricing"],
        notes={"pricing": "请在主动收件中核对本票补件。"},
        clarification="新来件待核，旧依据暂停。",
    )
    return _update(
        q, "收到可能影响当前依据的补件", document, holds=[*q.holds, issue], basis=q.basis + 1
    )()


def lift(a, q, document, reason):
    """A reversible hold can restore only its own unchanged professional basis."""
    allowed(a.id == q.owner_id)
    hold = q.holds[0] if len(q.holds) == 1 else {}
    require(
        not q.pending_id
        and hold.get("intake")
        and hold["link"] == document
        and hold.get("paused_version") == q.version
        and hold.get("owner_id") == a.id
        and hold.get("prior_basis") == q.basis - 1,
        "还有别的变化或待核来件，请逐项核实。",
    )
    return _update(q, reason, document, holds=[], basis=hold["prior_basis"])


def revise_received(a, pk, values, documents, reason):
    """Record the chosen fields only. Associations alone leave the formal values intact."""
    q = _one(a, pk)
    allowed(a.id == q.owner_id or a.role == LEAD)
    params = {k: getattr(q, k) for k in Register.model_fields if k != "to"}
    valid = Register.model_validate(params | values).model_dump()
    patch = {k: valid[k] for k in values}
    source_ids = {s["document"] for s in documents}
    holds = [h for h in q.holds if not (h.get("intake") and h["link"] in source_ids)]
    # Receiving evidence or correcting an input never signs a previous rate decision.
    for source in documents:
        unreviewed = adoption.outstanding(source, snapshot(q), values)
        if unreviewed:
            notes = {
                key: "请取得明确恢复核价的来件，再逐项核实。"
                if key == "pricing"
                else "请取得明确数量，再逐项核实。"
                if key in review.QUANTITIES
                else "关联补件仍需逐项核实。"
                for key in unreviewed
            }
            holds.append(
                dict(
                    link=source["link"],
                    source=source["sha"],
                    filename=source["subject"],
                    fields=unreviewed,
                    received_at=source["received_at"],
                    at=iso(a.at),
                    observations=[],
                    notes={key: notes[key] for key in unreviewed},
                    clarification="".join(dict.fromkeys(notes.values())),
                )
            )
    return _update(
        q,
        reason,
        ",".join(sorted(source_ids)),
        basis=q.basis + 1,
        checks={k: v for k, v in q.checks.items() if k not in patch},
        holds=holds,
        **patch,
    )()


def dismiss_copy(a, pk, document, reason):
    q = _one(a, pk)
    holds = [h for h in q.holds if not (h.get("intake") and h["link"] == document)]
    if holds == q.holds:
        return []
    return _update(q, reason, document, holds=holds, basis=q.basis + 1)()


def carry(a, q, evidence, materials, reason, *, linked=None):
    """Rehearse the same decision against the exact scoped evidence before the links exist."""
    from copy import copy

    target = copy(q)
    docs = []
    for m in materials:
        if m["sealed"] or not m.get("intact") or m["status"] not in {"pending", "linked"}:
            continue
        identity = m["document"]
        relation = linked.get(identity) if linked else None
        docs.append(
            dict(
                id=relation.object if relation else identity,
                document=identity,
                sha=m["sha"],
                version=relation.version if relation else 1,
                category=m["category"],
                body=adoption.source_map(m).get("body", ""),
                subject=m["subject"],
                parts=[],
                received_at=m["received_at"],
                amendment=m["amendment"],
                scoped_observations=[
                    x for x in adoption.options(m) if x["field"] in review.QUANTITIES and not x["prior"]
                ],
            )
        )
    for doc in docs:
        fields = {v["field"]: v for v in evidence if v["document"] == doc["document"]}
        if not fields:
            continue
        p = Verify(
            id=target.pk,
            version=target.version,
            link=doc["id"],
            accept=list(fields),
            reject=[],
            reason=reason,
            resolution=reason,
        )
        target.checks = review.decisions(a, target, p, doc, {}, docs, amendment=None)
        for key, decision in fields.items():
            stamp = target.checks[key]
            stamp.update(
                position=decision["source"],
                quote=decision["quote"],
                unit=decision["unit"],
                purpose=decision["purpose"],
                document=doc["document"],
                reading_version=decision["source_version"],
                amendment=doc["amendment"],
            )
    if linked:
        checks = {x["field"]: target.checks[x["field"]] for x in evidence}
        holds = []
        for h in q.holds:
            if h.get("intake"):
                holds.append(h)
            elif remaining := adoption.unsatisfied(h["fields"], h["received_at"], checks):
                holds.append(instructions.remaining(h, remaining))
        return _update(
            q,
            reason,
            ",".join(sorted(x["document"] for x in evidence)),
            basis=q.basis + 1,
            holds=holds,
            checks=target.checks,
        )()
    return review.missing(target.checks)


def preview_reuse(a, registration, d, patch, evidence, docs, reason):
    from copy import copy

    if registration:
        q = Inquiry(
            team_id=a.team, owner_id=a.id, registered_at=a.at, **registration.model_dump(exclude={"to"})
        )
    else:
        q = copy(d.inquiry)
        for k, v in patch.items():
            setattr(q, k, v)
        q.checks = {k: v for k, v in q.checks.items() if k not in patch}
    return carry(a, q, evidence, docs, reason)


def reuse(a, pk, evidence, docs, reason, linked):
    return carry(a, _one(a, pk), evidence, docs, reason, linked=linked)
