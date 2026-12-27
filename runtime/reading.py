# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""The server can propose and explain. Only a staff action can adopt the result."""

import hashlib
import json
import time

from core import access, mandates
from core.agent import RejectedProposal
from modules.inquiry.api import demands, first
from modules.mailroom.api import analysis
from modules.parties.api import correspondent


def _scope(a, r):
    party = correspondent(a, r.document.sender)
    records = list(demands.for_document(a, r.document_id))
    materials = [item for d in records for item in d.materials if item["document"] == str(r.document_id)]
    active = any(item["status"] == "pending" for item in materials)
    # Skip a known attachment only when all related demands agree on its history.
    archived = (
        set.intersection(*(set(m.get("historical_parts", [])) for m in materials))
        if materials
        else set()
    )
    # A shared original never borrows the combined rights of different owners.
    owners = {d.job.owner_id for d in records}
    delegate = mandates.valid(a, next(iter(owners))) if len(owners) == 1 else {}
    authorized = bool(delegate and party and "inquire" in party.get("roles", []) and active)
    authorized &= all(
        d.job.purpose == "inquiry" and (not d.inquiry_id or d.inquiry.owner_id == d.job.owner_id)
        for d in records
    )
    if any(m["amendment"] for m in materials):
        authorized &= "amend" in (party or {}).get("roles", [])
    return {
        "authorised": authorized,
        "principal": delegate,
        "owners": sorted(owners),
        "filed": any(m["status"] == "filed" for m in materials),
        **({"historical_parts": sorted(archived)} if archived else {}),
        "party_sha": hashlib.sha256(json.dumps(party, sort_keys=True).encode()).hexdigest(),
        "references": sorted({d.reference for d in records if d.reference}),
        "jobs": {str(d.pk): d.job.version for d in records},
    }


def claim(team):
    with access.receiver(team) as a:
        events = analysis.expired(a)
        ticket = None
        while (r := analysis.pending(a)) is not None:
            change, ticket = analysis.lease(a, r, _scope(a, r))
            events.append(change)
            if ticket:
                break
        if events:
            access.received(a, "read", events)
        return ticket


def _finish(team, ticket, state, detail, result, usage):
    with access.receiver(team) as a:
        r = analysis.current(a, ticket)
        if not r:
            return
        if r.state == "stopping":
            state, detail, result = "stopped", "本人已接管，未采用在途结果，已发请求仍可能计费。", {}
        elif not analysis.live(a, r, _scope(a, r)):
            state, detail, result = "stale", "原件、人工决定或委托已变化，未采用迟到结果。", {}
        change = analysis.end(r, state, detail, result, usage)
        access.received(a, "read", [change])


def _permitted(team, ticket):
    with access.receiver(team) as a:
        r = analysis.current(a, ticket)
        return bool(r and analysis.live(a, r, _scope(a, r)))


def _requested(team, ticket, usage):
    with access.receiver(team) as a:
        r = analysis.current(a, ticket)
        if not r or not analysis.live(a, r, _scope(a, r)):
            raise ValueError("inactive")
        r.usage = usage
        r.save(update_fields=["usage"])


def step(team, engine, transport=None):
    ticket = claim(team)
    if not ticket:
        return False
    context = ticket["context"]
    result, usage = {}, {}
    started = time.monotonic()
    state, detail = "off", "这份原件不在外部模型授权范围内，可继续手工办理。"
    try:
        allowed = transport is None or transport.permit(
            ticket["sha"],
            context,
            lambda: _permitted(team, ticket),
            principal=ticket["principal"],
            attempt=ticket["attempt"],
            work=ticket["work"],
            reserve=lambda usage: _requested(team, ticket, usage),
        )
    except Exception:
        allowed = False
    if allowed and _permitted(team, ticket):
        try:
            answer = engine.propose(first.skill(), context)
            usage = answer.invocation
            result = first.verify(answer.data, context["sources"], ticket["cells"], ticket["reference"])
            if result["items"]:
                state, detail = "ready", "已生成待核候选，未改变正式业务。"
            else:
                state, detail = "manual", "模型没有返回可核实的候选，请人工核对原件。"
        except RejectedProposal as error:
            usage = error.invocation
            state, detail = "rejected", "工具提议格式未通过检查，未采用。请人工核对原件。"
        except Exception:
            # Never disclose vendor output. A network or validation fault may follow a paid request.
            state, detail = "unknown", "没有可用答复，可能已计费，不会自动重试。请人工核对原件。"
    if transport is not None:
        usage = transport.ledger.usage | usage
        if not usage.get("request") and state == "unknown":
            state, detail = "off", "外部请求未发出，请检查模型配置及授权额度，或直接核对原件。"
    usage = dict(usage, elapsed_ms=round(1000 * (time.monotonic() - started)))
    _finish(team, ticket, state, detail, result, usage)
    return True
