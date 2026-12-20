# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""The only command bus. Recheck the same typed action at preview and commit."""

import hashlib
import json
from typing import Annotated
from uuid import UUID

from pydantic import Field

from core import access
from core.contracts import Action, Input, LEAD, Plan, READ, Text, Version, allowed, found, iso
from modules.inquiry import api as inquiry


class Suspend(Input):
    member: Version
    substitute: Version
    reason: Text


def suspend(a, p):
    member = access.suspension(a, p.member, p.substitute, p.reason)
    transfer = inquiry.replace_person(a, p.member, p.substitute, p.reason)
    return Plan(member.title, member.impact | transfer.impact, lambda: transfer.apply() + member.apply())


SUSPEND = Action(
    "team.suspend",
    "离岗与替补",
    frozenset({LEAD}),
    Suspend,
    suspend,
    "主管应立即指定其他有效替补，保留原回复期限。",
)
ACTIONS = {act.name: act for act in (*inquiry.ACTIONS, SUSPEND)}


class Request(Input):
    data: dict


class Confirmation(Request):
    key: Annotated[str, Field(pattern=r"^[A-Za-z0-9_.:-]{1,100}$")]
    ticket: Annotated[str, Field(min_length=1, max_length=100000)]


def execute(a, name, mode, body):
    action = found(ACTIONS.get(name))
    allowed(a.role in action.roles)
    envelope = (Request if mode == "preview" else Confirmation).model_validate(body)
    payload = action.input.model_validate(envelope.data)
    normalized = json.dumps(payload.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(normalized.encode()).hexdigest()
    if mode == "commit":
        result = access.previous(a, envelope.key, name, digest)
        if result:
            return result
    plan = action.prepare(a, payload)
    if mode == "preview":
        return access.preview(a, action, digest, plan)
    return access.record(a, name, envelope.key, digest, envelope.ticket, plan)


class Lookup(Input):
    topic: str
    object: UUID | None = None


def query(a, body):
    request = Lookup.model_validate(body)
    allowed(a.role in READ and request.topic == "inquiry")
    rows = [inquiry.read(a, request.object)] if request.object else inquiry.all_rows(a)
    return {"topic": request.topic, "rows": rows, "total": len(rows), "at": iso(a.at), "complete": True}


class Trail(Input):
    kind: str
    object: UUID


def events(a, body):
    req = Trail.model_validate(body)
    allowed(a.role in READ and req.kind == "inquiry")
    inquiry.read(a, req.object)
    return access.history(a, req.kind, str(req.object))


def identity(a):
    return {
        "id": a.id,
        "team": a.team,
        "role": a.role,
        "name": a.name,
        "at": iso(a.at),
        "members": access.colleagues(a),
        "actions": [op.name for op in ACTIONS.values() if a.role in op.roles],
    }
