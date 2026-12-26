# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""One authorized snapshot per page load, including permissions and pending work."""

from functools import cache
from uuid import UUID

from core.contracts import COST, Input, PROCURE, READ, SELL, iso
from modules.procurement.api import helpdesk, reviews
from . import assistance, buying, cowork, operations, inbox, decisions, tracking


class Load(Input):
    inquiry: UUID | None = None


def page(a, body):
    req = Load.model_validate(body)
    me = operations.identity(a)
    rows = operations.query(a, {"topic": "inquiry"})["rows"] if a.role in READ else []
    current = next((r for r in rows if r["id"] == str(req.inquiry)), None)
    response = {
        "me": me,
        "catalog": operations.catalog(a, {}),
        "rows": rows,
        "q": current,
        "events": [],
        "party": None,
        "docs": [],
        "pendingSource": None,
        "extractions": {},
        "rates": [],
        "drafts": [],
        "desk": None,
        "help": [],
        "coverage": None,
        "can_request": False,
        "review_state": None,
        "review_log": None,
        "requires_review": False,
    }
    if current and me["inbox"]:
        response["intake_id"] = inbox.related(a, current["id"])
    if current:
        uid = current["id"]
        if a.role in COST:
            response["requires_review"] = reviews.protected(a, uid)
            assignment = next(decisions.assignments(a, uid), None)
            if assignment:
                review = assignment[2]
                response["review_state"] = review.job.state if review else "rates"
                if review:
                    response["review_log"] = decisions.review_history(a, review, current["owner_id"])
            response["help"] = helpdesk.history(a, uid)
        facts, basis = cowork.snapshot(a, uid)
        response["desk"] = cowork.state(a, uid, basis) | {"records": cowork.history(a, uid, basis)}
        response["events"] = operations.events(a, {"kind": "inquiry", "object": uid})["events"]
        response["pendingSource"] = facts.get("pending")
        for key in ("docs", "rates", "drafts"):
            response[key] = facts[key]
        if "party.confirm" in me["actions"]:
            response["party"] = operations.query(a, {"topic": "party", "object": uid})["rows"][0]
        if a.role in COST:
            h = helpdesk.active(a).filter(inquiry=uid).first()
            response["can_request"] = bool(
                not h
                and a.id == current["owner_id"]
                and a.role in SELL
                and helpdesk.needs_help(a, current, response["rates"])
            )
            if h and h.job.state == "accepted":
                rates = response["rates"]
                pending = []
                if a.role in PROCURE and a.id == h.job.owner_id:
                    q, party, _ = buying.evaluate(a, uid)
                    pending = buying.missing(a, q, party, rates)
                response["coverage"] = helpdesk.coverage(a, h, rates, pending)
        if "extract" in me["skills"]:
            response["extractions"] = assistance.extractions(a, {"inquiry": uid})["records"]
    return response


class Incoming(Input):
    item: UUID | None = None


def intake(a, body):
    """Read the authorized queue, clocks and selected history under the same office lock."""
    req = Incoming.model_validate(body)
    me = operations.identity(a)
    records = operations.query(a, {"topic": "intake"})["rows"]
    coverage = operations.query(a, {"topic": "coverage"})["rows"][0] if a.role in READ else None
    current = next((r for r in records if r["id"] == str(req.item)), None)
    if not current and records:
        current = next((r for r in records if r["pending_id"] == a.id), None) or next(
            (r for r in records if r["owner_id"] == a.id and r["pending_count"]), records[0]
        )
    events = (
        operations.events(a, {"kind": "demand", "object": current["id"]})["events"] if current else []
    )
    if current:
        item_key = current["inquiry"] or current["id"]
        for duty in operations.query(a, {"topic": "work", "object": item_key})["rows"]:
            if duty["kind"] in ("demand", "inquiry"):
                current["schedule"] = duty
    # Only the selected task needs the original, proposed fields, manual decisions and receipts.
    cards = [
        {
            k: r[k]
            for k in (
                "id",
                "reference",
                "purpose",
                "inquiry",
                "version",
                "owner",
                "owner_id",
                "pending",
                "pending_id",
                "subject",
                "latest",
                "pending_count",
            )
        }
        | dict(
            count=len(r["materials"]),
            customer=r["party"].get("customer", ""),
            attention=bool(r["issues"]),
            activity=[(m["reading"].get("version"), len(m.get("arrivals", []))) for m in r["materials"]],
            inquiry_version=r["current"]["version"] if r["current"] else None,
        )
        for r in records
    ]
    return dict(me=me, records=cards, coverage=coverage, item=current, events=events)


def board(a, body):
    """Return the decision and the current person's editor under one office lock."""
    from core.contracts import allowed, found
    from modules.pricing import api as pricing

    allowed(a.role in COST)
    req = Load.model_validate(body)
    # These references die with this read. Neither previews nor later polls may reuse them.
    prices = cache(buying.priced)
    schedule = tracking.scheduled(a)
    items = decisions.rows(a, prices=prices, schedule=schedule)
    # Only direct work belongs above the current decision. Leave reminders and escalations
    # in the work list. An invitation can precede the very first completed rate check.
    queue = [
        {k: t[k] for k in ("kind", "inquiry", "reference", "pending_id", "due_at", "late")}
        for t in tracking.rows(a, schedule=schedule)
        if (t["kind"] in {"help", "draft_review"} and a.id in (t["owner_id"], t["pending_id"]))
        or (t["kind"] == "inquiry" and t["pending_id"] == a.id)
    ]
    priority = {}
    for t in queue:
        priority.setdefault(t["inquiry"], t["due_at"])
    items.sort(key=lambda item: priority.get(item["inquiry"], "z"))
    current = next((item for item in items if item["inquiry"] == str(req.inquiry)), None)
    if req.inquiry:
        found(current)
    elif items:
        current = items[0]
    menu = [
        {k: item[k] for k in ("inquiry", "reference", "customer", "state", "due_at", "seller", "route")}
        for item in items
    ]
    if not current:
        return {"items": menu, "item": None, "tasks": queue}
    uid = current["inquiry"]
    latest = helpdesk.history(a, uid, limit=1)[0]
    if latest["state"] != "done" and (
        current["seller"] or a.id in (latest["owner_id"], latest["pending_id"])
    ):
        current["rate_work"] = {
            k: latest.get(k) for k in ("state", "owner", "pending", "pending_id", "due_at", "reason")
        } | {"late": iso(a.at) >= latest["due_at"]}
    facts, basis = cowork.snapshot(a, uid, prices=prices)
    seller = current["seller"] and not facts["q"]["holds"] and not facts["q"]["missing"]
    desk = cowork.state(a, uid, basis, seller_facts=facts if seller else None)
    if prior := desk.get("prior_edit"):
        if not any(o["link"] == prior["link"] and o["verified"] for o in current["options"]):
            del desk["prior_edit"]
    if (w := (desk["view"] or {}).get("working")) and current["seller"]:
        rate = next((o for o in current["options"] if o["link"] == w["link"] and o["verified"]), None)
        if rate:
            desk["trial"] = pricing.trial(rate["cost"], w["sale"], rate["current"] or rate["previous"])
    pending = None
    if current["seller"] and any(h.get("intake") for h in facts["q"]["holds"]):
        pending = dict(
            item=inbox.related(a, uid),
            quote=facts.get("pending", {}).get("quote"),
        )
    return dict(
        items=menu,
        tasks=queue,
        item=current,
        desk=desk,
        q=facts["q"],
        docs=facts["docs"],
        pending=pending,
        at=iso(a.at),
        actor=a.id,
    )
