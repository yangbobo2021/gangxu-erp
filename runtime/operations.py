# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""The only command bus. Recheck the same typed action at preview and commit."""

import hashlib
import json
from typing import Annotated
from uuid import UUID

from pydantic import Field

from core import access, mandates
from . import inbox, intake, buying, assistance, changes, discovery, readmodels, verification, decisions
from modules.parties import api as parties
from core.access import principal as principal
from core.contracts import Action, Input, LEAD, Plan, READ, Text, Version, allowed, found, iso
from modules.inquiry import api as inquiry
from modules.mailroom import api as mail
from core.contracts import FOLLOW, PROCURE, COST
from modules.pricing import api as pricing
from modules.procurement.api import helpdesk, reviews, office, cover


class Suspend(Input):
    member: Version
    substitute: Version
    reason: Text


def suspend(a, p):
    member = access.suspension(a, p.member, p.substitute, p.reason)
    help_versions, hand_back = helpdesk.substitute(a, p.member, p.substitute, p.reason)
    review_versions, close = reviews.substitute(a, p.member, p.substitute, p.reason)
    move_member = member.apply
    member = Plan(
        member.title,
        member.impact | {"help": help_versions, "draft_reviews": review_versions},
        lambda: hand_back() + close() + move_member(),
    )
    transfer = inquiry.replace_person(a, p.member, p.substitute, p.reason)
    if not mail.mailbox.configured(a):
        return Plan(
            member.title, member.impact | transfer.impact, lambda: transfer.apply() + member.apply()
        )
    versions, move = inquiry.demands.replace_plan(a, p.member, p.substitute)
    duty = mail.mailbox.box(a)
    sub = access.colleague(a, p.substitute, FOLLOW | {"buy", "finance", "ops"})

    def apply():
        changes = transfer.apply() + move(p.reason)
        changes += mail.mailbox.replace_duty(a, p.member, sub, p.reason)
        return changes + member.apply()

    return Plan(
        member.title,
        member.impact
        | transfer.impact
        | {"jobs": versions, "duty": duty.duty.name, "grant": duty.version},
        apply,
    )


SUSPEND = Action(
    "team.suspend",
    "离岗与替补",
    frozenset({LEAD}),
    Suspend,
    suspend,
    "主管应立即指定其他有效替补，保留原回复期限。",
)


MAIL = (
    Action(
        "mail.link",
        "关联原件",
        FOLLOW | PROCURE,
        mail.Attach,
        changes.link,
        "只关联本机构当前有权核实的原件。",
    ),
    Action(
        "mail.unlink",
        "纠正关联",
        FOLLOW | PROCURE,
        mail.Unlink,
        changes.unlink,
        "撤销一份归属，原件不删除。",
    ),
)
PARTY = Action(
    "party.confirm",
    "核实客户与付款方",
    FOLLOW,
    parties.Confirm,
    readmodels.verify_identity,
    "主责或主管按当前客户原件与有效约定确认，不代表授信。",
)
ACTIONS = {
    act.name: act
    for act in (
        *inquiry.ACTIONS,
        mandates.WORK,
        *intake.ACTIONS,
        *inbox.ACTIONS,
        *MAIL,
        *buying.ACTIONS,
        *buying.ASSIST,
        *verification.ACTIONS,
        SUSPEND,
        PARTY,
    )
}


class Request(Input):
    data: dict
    preparation: UUID | None = None


class Confirmation(Request):
    key: Annotated[str, Field(pattern=r"^[A-Za-z0-9_.:-]{1,100}$")]
    ticket: Annotated[str, Field(min_length=1, max_length=100000)]


def execute(a, name, mode, body):
    if name.startswith("intake."):
        allowed(mail.mailbox.configured(a))
    action = found(ACTIONS.get(name))
    allowed(a.role in action.roles)
    envelope = (Request if mode == "preview" else Confirmation).model_validate(body)
    payload = action.input.model_validate(envelope.data)
    values = payload.model_dump(mode="json")
    if name == "buy.respond" and values["recipient"] is None and values["contact_version"] is None:
        values.pop("recipient")
        values.pop("contact_version")
    if name == "buy.respond" and values["draft"] is None and values["draft_version"] is None:
        values.pop("draft")
        values.pop("draft_version")
    if name == "buy.request" and values.get("targets") is None:
        values.pop("targets", None)
    if name == "draft.save" and values["opened"] is None:
        # Older receipts already included edit_revision, but not the independent form's basis.
        values.pop("opened")
    if name == "buy.select" and values["review"] is None and values["review_version"] is None:
        # Preserve the digest of already committed, unscoped selections.
        values.pop("review")
        values.pop("review_version")
    if envelope.preparation:
        values = dict(data=values, preparation=str(envelope.preparation))
    normalized = json.dumps(values, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(normalized.encode()).hexdigest()
    if mode == "commit":
        result = access.previous(a, envelope.key, name, digest)
        if result:
            return result
    proposal = (
        assistance.preparation.for_action(a, envelope.preparation, name, payload)
        if envelope.preparation
        else None
    )
    plan = action.prepare(a, payload)
    if name in {"inquiry.accept", "inquiry.decline", "inquiry.assign"}:
        hand = intake.handover(a, plan, payload)

        def move():
            effects = hand.apply()
            after = effects[0].after
            return (
                effects
                + helpdesk.changes_for_handover(a, after, payload.reason)
                + reviews.for_owner(a, after["id"], after["owner_id"], payload.reason)
            )

        impact = _follow_up(a, name, payload, hand.impact)
        plan = Plan(hand.title, impact, move)
    if name == "inquiry.register" and mail.mailbox.configured(a):
        intake.check_manual(a, payload)
    if mode == "preview":
        return access.preview(a, action, digest, plan)
    result = access.record(a, name, envelope.key, digest, envelope.ticket, plan)
    if proposal:
        assistance.preparation.applied(a, proposal, result)
    assistance.preparation.react(a, result)
    return result


def _follow_up(a, name, payload, impact):
    """Bind both outstanding invitations and work already taken to this confirmation."""
    work = list(helpdesk.active(a).filter(inquiry=payload.id))
    selecting = list(reviews.active(a).filter(inquiry=payload.id))
    if not work and not selecting:
        return impact
    owner = impact["owner"]
    next_owner = impact.get("pending") or impact["next_owner"]
    offering = name == "inquiry.assign"
    declining = name == "inquiry.decline"
    incoming = payload.to if offering else a.id
    if declining:
        note = f"只退回整票邀请。{owner}继续跟进客户和在途工作。"
    else:
        note = f"只邀请{next_owner}接手整票，接手前由{owner}负责。" if offering else ""
        note += f"接手后由{next_owner}跟进客户和在途工作。"
    if work:
        impact = impact | {"waiting_help": {str(h.pk): h.job.version for h in work}}
        for h in work:
            job = h.job
            if job.state == "offered":
                if not declining and job.pending_id == incoming:
                    note += f"接手整票后撤回给{next_owner}本人的核价邀请，需重新安排核价。"
                    continue
                note += f"{job.pending.name}还未接手核价，原邀请保留。"
            else:
                note += f"{job.owner.name}已接手核价。"
            due = iso(job.due_at)[:16].replace("T", " ")
            note += f"核价期限仍为 {due}（上海），"
            note += ("整票接手后" if not declining else "") + f"交回给{next_owner}。"
    if selecting:
        impact = impact | {"draft_reviews": {str(r.job_id): r.job.version for r in selecting}}
        note += "原送选不变。" if declining else f"整票接手后原送选退回给{next_owner}重新核对。"
    return impact | {"follow_up": note}


discovery.validate(discovery.TOPICS, ACTIONS)
query = discovery.query


@mail.mailbox.one_read
def catalog(a, body):
    Input.model_validate(body)
    return discovery.catalog(a, ACTIONS) | {"skills": assistance.discover(a)}


class Trail(Input):
    kind: str
    object: UUID


def events(a, body):
    req = Trail.model_validate(body)
    if req.kind == "cover":
        cover.visible(a, req.object)
        return access.history(a, req.kind, str(req.object))
    if req.kind == "method":
        found(office.own(a).filter(pk=req.object).first())
        return access.history(a, req.kind, str(req.object))
    if req.kind == "draft_review":
        allowed(a.role in COST)
        r = reviews.one(a, req.object)
        q = inquiry.read(a, r.inquiry)
        allowed(a.id in (r.requester_id, r.reviewer_id, q["owner_id"]))
        return access.history(a, req.kind, str(req.object))
    if req.kind == "help":
        allowed(a.role in COST)
        h = helpdesk.one(a, req.object)
        inquiry.read(a, h.inquiry)
        return access.history(a, "help", str(h.job_id))
    if req.kind == "demand":
        allowed(mail.mailbox.configured(a))
        inquiry.demands.one(a, req.object)
        return access.history(a, "demand", str(req.object))
    if req.kind in {"selection", "rate_check"}:
        allowed(a.role in PROCURE or a.role == "sales")
        if req.kind == "selection":
            inquiry.read(a, req.object)
        else:
            mail.read(a, req.object, active=False)
        return access.history(a, req.kind, str(req.object))
    if req.kind == "draft":
        allowed(a.role in COST)
        inquiry.read(a, pricing.existing(a, req.object))
        return access.history(a, req.kind, str(req.object))
    if req.kind == "party":
        allowed(a.role in FOLLOW)
        inquiry.read(a, req.object)
        return access.history(a, req.kind, str(req.object))
    if req.kind == "link":
        mail.read(a, req.object, active=False)
        return access.history(a, req.kind, str(req.object))
    allowed(a.role in READ and req.kind == "inquiry")
    inquiry.read(a, req.object)
    return access.history(a, req.kind, str(req.object))


@mail.mailbox.one_read
def identity(a):
    return {
        "id": a.id,
        "authority": a.authority,
        "team": a.team,
        "role": a.role,
        "name": a.name,
        "at": iso(a.at),
        "members": access.colleagues(a),
        "sources": mail.available(a, self_buy=bool(office.self_grant(a))),
        "decisions": decisions.involved(a),
        "inbox": a.role in inbox.ROLES and mail.mailbox.configured(a),
        "mandate": mandates.personal(a) if a.role in FOLLOW and mail.mailbox.configured(a) else None,
        "skills": list(assistance.discover(a)),
        "prepare": assistance.preparation.authorized(a),
        "can_prepare": a.role in COST and mail.mailbox.configured(a) and mail.mailbox.box(a).model,
        "actions": [op.name for op in ACTIONS.values() if discovery.available_to(a, op)],
    }


def original(a, pk, position):
    link = mail.read(a, pk, active=False)
    inquiry.read(a, link["inquiry"])
    return mail.original(a, pk, position)


class Source(Input):
    inquiry: UUID
    link: UUID


def observations(a, body):
    allowed(a.role in FOLLOW)
    p = Source.model_validate(body)
    inquiry.read(a, p.inquiry)
    doc = found(next((d for d in mail.rows(a, p.inquiry) if d["id"] == str(p.link)), None))
    return {"observed": inquiry.observations(doc)}
