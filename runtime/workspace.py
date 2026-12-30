# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""One authorized snapshot per page load, including permissions and pending work."""

from functools import cache
from uuid import UUID

from core import access
from core.contracts import COST, Input, PROCURE, READ, SELL, iso
from modules.mailroom.api import mailbox
from modules.pricing import api as pricing
from modules.procurement.api import billing, helpdesk, reviews, cover, office
from . import assistance, buying, cowork, operations, inbox, decisions, tracking


class Load(Input):
    inquiry: UUID | None = None


def direct_work(a, schedule):
    # Only direct work belongs above the current decision. Leave reminders and escalations
    # in the work list. An invitation can precede the very first completed rate check.
    return [
        {k: t[k] for k in ("kind", "inquiry", "reference", "pending_id", "due_at", "late")}
        for t in tracking.rows(a, schedule=schedule)
        if (t["kind"] in {"help", "draft_review"} and a.id in (t["owner_id"], t["pending_id"]))
        or (t["kind"] == "inquiry" and t["pending_id"] == a.id)
    ]


@mailbox.one_read
def page(a, body):
    req = Load.model_validate(body)
    me = operations.identity(a)
    rows = operations.query(a, {"topic": "inquiry"})["rows"] if a.role in READ else []
    current = next((r for r in rows if r["id"] == str(req.inquiry)), None)
    watch = a.role in COST and mailbox.configured(a)
    schedule = tracking.scheduled(a) if watch else []
    response = {
        "me": me,
        "tasks": direct_work(a, schedule) if watch else None,
        "catalog": operations.catalog(a, {}),
        "rows": rows,
        "q": current,
        "events": [],
        "party": None,
        "docs": [],
        "pendingSource": None,
        "intake_id": None,
        "unverified": {},
        "extractions": {},
        "rates": [],
        "drafts": [],
        "desk": None,
        "help": [],
        "coverage": None,
        "candidates": [],
        "supplements": [],
        "can_request": False,
        "review_state": None,
        "review_log": None,
        "requires_review": False,
        "commissioned": [],
        "method": None,
        "standins": [],
        "cover": None,
    }
    if current:
        uid = current["id"]
        response["cover"] = next(
            (
                cover.info(c)
                for c in cover.open_items(a).filter(inquiry=uid)
                if a.id in (c.worker_id, c.principal_id)
            ),
            None,
        )
        if response["cover"]:
            response["cover"]["note"] = operations.events(
                a, dict(kind="cover", object=response["cover"]["job"])
            )["events"][0]["reason"]
        if current["owner_id"] == a.id and a.role in SELL:
            response["standins"] = list(cover.staff(a).values("id", "name"))
        if a.role in COST:
            response["method"] = office.suggestions(a, current)
            response["requires_review"] = reviews.protected(a, uid)
            assignment = next(decisions.assignments(a, uid), None)
            if assignment:
                review = assignment[2]
                response["review_state"] = review.job.state if review else "rates"
                if review:
                    response["review_log"] = decisions.review_history(a, review, current["owner_id"])
            response["help"] = helpdesk.history(a, uid)
            if response["help"] and response["help"][0]["state"] in {"offered", "accepted"}:
                task = response["help"][0]
                task["note"] = operations.events(a, {"kind": "help", "object": task["id"]})["events"][0][
                    "reason"
                ]
                for check in schedule:
                    if check["kind"] == "help" and check["id"] == task["id"]:
                        task["next_check"] = check["next_check"]
        facts, basis = cowork.snapshot(a, uid)
        response["desk"] = cowork.state(a, uid, basis) | {"records": cowork.history(a, uid, basis)}
        response["events"] = operations.events(a, {"kind": "inquiry", "object": uid})["events"]
        response["pendingSource"] = facts.get("pending")
        for key in ("docs", "rates", "drafts"):
            response[key] = facts[key]
        if me["inbox"]:
            response.update(inbox.registration(a, current, response["docs"]))
        if "party.confirm" in me["actions"]:
            response["party"] = operations.query(a, {"topic": "party", "object": uid})["rows"][0]
        if a.role in COST:
            response["billing"] = {
                r["link"]: billing(current, r) for r in response["rates"] if r["eligible"]
            }
            h = helpdesk.active(a).filter(inquiry=uid).first()
            response["can_request"] = bool(
                not h
                and not response["cover"]
                and "buy.request" in me["actions"]
                and a.id == current["owner_id"]
                and a.role in SELL
                and helpdesk.needs_help(a, current, response["rates"])
            )
            if (
                not h
                and response["method"]
                and response["method"]["self_buy"]
                and not response["requires_review"]
                and not current["pending_id"]
                and not response["cover"]
            ):
                q, party, offers = buying.evaluate(a, uid)
                candidates, _, supplements = buying.batch(a, q, party, offers, response["docs"])
                response.update(candidates=candidates, supplements=supplements)
            if h and h.job.state == "accepted":
                rates = response["rates"]
                pending = []
                if a.role in PROCURE and a.id == h.job.owner_id:
                    q, party, _ = buying.evaluate(a, uid)
                    candidates, pending, supplements = buying.batch(a, q, party, rates, response["docs"])
                    if h.basis == q["basis"] and not q["holds"]:
                        if h.scope.get("fixed"):
                            candidates = []
                            supplements = [
                                r for r in supplements if r["parent_link"] in h.scope["fixed"]
                            ]
                        response["candidates"] = candidates
                        response["supplements"] = supplements
                response["coverage"] = helpdesk.coverage(a, h, rates, pending)
                if (
                    h.scope.get("proposal")
                    and h.job.owner_id == a.id
                    and response["coverage"]["complete"]
                    and "draft.save" in me["actions"]
                ):
                    commission = dict(
                        job=str(h.pk), worker=a.id, grant=h.scope["proposal"], version=h.job.version
                    )
                    approved = pricing.commissioned(a, uid, commission)
                    response["commissioned"] = [
                        d["id"] for d in response["drafts"] if d["current"] and d["id"] in approved
                    ]
        if "extract" in me["skills"]:
            response["extractions"] = assistance.extractions(a, {"inquiry": uid})["records"]
    return response


class Incoming(Input):
    item: UUID | None = None


@mailbox.one_read
def intake(a, body):
    """Read the authorized queue, clocks and selected history under the same office lock."""
    req = Incoming.model_validate(body)
    me = operations.identity(a)
    records = operations.query(a, {"topic": "intake"})["rows"]
    coverage = operations.query(a, {"topic": "coverage"})["rows"][0] if a.role in READ else None
    # Use the live review clock. The job's original next_check is retained for history.
    schedule = {
        item["id"]: item
        for item in operations.query(a, {"topic": "work"})["rows"]
        if item["kind"] in ("demand", "inquiry")
    }

    transfers = access.last_handoffs(
        a, "demand", [r["id"] for r in records if r["owner_id"] == a.id and not r["pending_id"]]
    )
    for record in records:
        change = transfers.get(record["id"])
        if (
            change
            and change[0] == record["version"]
            and change[1] in ("inquiry.decline", "intake.transfer")
        ):
            record["returned_by"] = change[2]
        if duty := schedule.get(record["inquiry"] or record["id"]):
            record["schedule"] = duty

    def priority(record):
        mine = record["owner_id"] == a.id
        invited = record["pending_id"] == a.id
        waiting = record["state"] == "waiting"
        actionable = (
            invited or record.get("returned_by") or (mine and record["pending_count"] and not waiting)
        )
        pending = mine and (record["pending_id"] or record["pending_count"])
        when = record.get("schedule", record)
        if mine and when.get("late"):
            return -2, when["due_at"]
        if mine and when.get("follow_due"):
            return -1, when["follow_at"]
        group = 0 if actionable else 1 if pending else 2
        return group, min(when["due_at"], when["next_check"])

    records.sort(key=priority)
    current = next((r for r in records if r["id"] == str(req.item)), records[0] if records else None)
    events = (
        operations.events(a, {"kind": "demand", "object": current["id"]})["events"] if current else []
    )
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
                "state",
            )
        }
        | dict(
            count=len(r["materials"]),
            due_at=r.get("schedule", r)["due_at"],
            next_check=r.get("schedule", r)["next_check"],
            follow_at=r.get("schedule", {}).get("follow_at"),
            follow_due=r.get("schedule", {}).get("follow_due", False),
            late=r.get("schedule", {}).get("late", False),
            customer=r["party"].get("customer", ""),
            attention=bool(r["issues"]),
            returned_by=r.get("returned_by"),
            activity=[(m["reading"].get("version"), len(m.get("arrivals", []))) for m in r["materials"]],
            inquiry_version=r["current"]["version"] if r["current"] else None,
        )
        for r in records
    ]
    checks = []
    if current and current.get("schedule"):
        checks = access.review_notes(a, "demand:" + current["id"])
    return dict(me=me, records=cards, coverage=coverage, item=current, events=events, checks=checks)


@mailbox.one_read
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
    queue = direct_work(a, schedule)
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
        return {"items": menu, "item": None, "tasks": queue, "actor": a.id, "at": iso(a.at)}
    uid = current["inquiry"]
    latest = helpdesk.history(a, uid, limit=1)[0]
    if latest["state"] != "done" and (
        current["seller"] or a.id in (latest["owner_id"], latest["pending_id"])
    ):
        current["rate_work"] = {
            k: latest.get(k) for k in ("state", "owner", "pending", "pending_id", "due_at", "reason")
        } | {"late": iso(a.at) >= latest["due_at"], "progress": latest["scope"].get("progress")}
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
        demand = inbox.related(a, uid)
        change = inbox.weight_change(a, demand, facts["q"], facts.get("pending")) if demand else None
        pending = dict(
            item=demand,
            quote=facts.get("pending", {}).get("quote"),
            cost_changes=buying.weight_impacts(a, current, prices(a, uid), change),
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
