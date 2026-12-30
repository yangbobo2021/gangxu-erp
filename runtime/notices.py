# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Rebuild one personal status per item. Polls never write or dispatch work."""

from core.contracts import Input, COST, FOLLOW, OPS, LEAD, iso
from modules.mailroom.api import mailbox
from modules.procurement.api import cover, helpdesk
from modules.inquiry import api as inquiry
from . import decisions, tracking, inbox

STATES = {
    "price": "核价已交回，请拟定内部售价",
    "priced": "已有内部稿，请核对送选",
    "offered": "有指定稿等你接手",
    "accepted": "请核对指定稿并决定是否选用",
    "selected": "已内部选用，未发给客户",
    "historical": "原选用依据已变，请重核",
    "returned": "核价已交回，尚未选用",
    "hold": "核价依据待核实",
    "sentback": "送选已退回",
    "stale": "送选条件已变，需重新安排",
}


@mailbox.one_read
def list_work(a, body):
    Input.model_validate(body)
    work = {}
    scheduled = tracking.scheduled(a) if mailbox.configured(a) or a.role in COST | {OPS} else []

    def add(key, rank, state, title, path, due, owner, phase, *, next_check=None):
        # A completed internal step must not conceal the owner's open obligation.
        previous = work.get(key)
        if key and (
            not previous or (state == "done", rank) < (previous["state"] == "done", previous["rank"])
        ):
            work[key] = dict(
                key=key,
                rank=rank,
                state=state,
                title=title,
                path=path,
                due=due,
                owner=owner,
                next_check=next_check,
                phase=phase,
                late=bool(due and due <= iso(a.at) and state != "done"),
            )

    decisions_open = []
    selected_for_customer = set()
    if a.role in COST:
        for item in decisions.rows(a, schedule=scheduled):
            uid = item["inquiry"]
            decisions_open.append(uid)
            r = item["review"] or {}
            phase = item["state"]
            if item["seller"] and phase == "selected":
                selected_for_customer.add(uid)
            status = "todo"
            title = STATES[phase]
            who = item["owner"]
            if phase in ("offered", "accepted"):
                if phase == "accepted":
                    who = r["reviewer"]
                if a.role == LEAD and not item["seller"] and phase == "offered":
                    title = f"请你接手指定稿，决定是否选用。{who}仍跟进客户"
                if item["seller"]:
                    status, title = (
                        "waiting",
                        "等待" + r["reviewer"] + ("接手指定稿" if phase == "offered" else "核实指定稿"),
                    )
            if phase in ("selected", "returned") or (phase == "sentback" and not item["seller"]):
                status = "done"
            add(
                uid,
                3,
                status,
                item["reference"] + " · " + title,
                "/decisions/" + uid,
                r.get("due_at") if phase in ("offered", "accepted") else item["due_at"],
                who,
                phase + ":" + str(r.get("version", item["basis"])),
                next_check=r.get("next_check") or item["next_check"],
            )
        for h in helpdesk.active(a):
            uid = str(h.inquiry)
            q = inquiry.read(a, uid)
            if a.id == q["owner_id"]:
                who = (h.job.pending or h.job.owner).name
                add(
                    uid,
                    2,
                    "waiting",
                    q["reference"] + " · 等待" + who + ("接手核价" if h.job.pending else "核价"),
                    "/inquiries/" + uid,
                    iso(h.job.due_at),
                    h.job.owner.name,
                    "rates:" + str(h.job.version),
                    next_check=iso(h.job.next_check),
                )
    for t in tracking.rows(a, schedule=scheduled):
        kind, uid = t["kind"], t["inquiry"]
        if a.role == OPS and kind != "cover":
            continue
        if kind == "draft_review" and uid in work:
            continue
        if kind == "cover":
            if a.role not in FOLLOW | {OPS}:
                continue
            c = next(
                (
                    c
                    for c in cover.open_items(a).filter(pk=t["id"])
                    if a.id in (c.worker_id, c.principal_id)
                ),
                None,
            )
            if not c:
                continue
        key = uid or t["id"]
        path = "/inquiries/" + uid if uid else "/inbox/" + t["id"]
        rank = 4 if kind == "inquiry" else 1
        phase = kind + ":" + str(t["version"])
        title = t["purpose"]
        who = t["pending"] or t["owner"]
        state = "waiting" if t["pending_id"] and a.id != t["pending_id"] else "todo"
        if t["pending_id"] == a.id:
            title = "请接手" + title
        elif state == "waiting":
            title = "等" + who + "接手"
        source_version = None
        if kind == "inquiry" and a.role in FOLLOW:
            q = inquiry.read(a, uid)
            if any(h.get("intake") for h in q["holds"]) and (pk := inbox.related(a, uid)):
                rank, path, title = 0, "/inbox/" + pk, "客户补件待核对"
                source_version = q["version"]
            elif t["pending_id"] == a.id:
                rank, title = 1, "请接手客户询价"
            elif uid in selected_for_customer and t["owner_id"] == a.id and not t["pending_id"]:
                title = "已内部选用，仍需跟进" + title
                path = "/decisions/" + uid
        if kind == "help":
            path += "#compare"
        if kind == "demand" and t.get("follow_at") and not t.get("follow_due"):
            state = "waiting"
            title = "等客户补充资料"
        if kind == "help" and t["owner_id"] == a.id and not t["pending_id"]:
            title = "核实采购成本并交回"
        if kind == "gap":
            path = "/inbox"
        add(
            key,
            rank,
            state,
            (t["reference"] + " · " if t["reference"] else "") + title,
            path,
            t["due_at"],
            t["owner"],
            phase,
            next_check=t["next_check"],
        )
        if source_version and key in work:
            work[key]["source_version"] = source_version
        if kind == "help" and key in work:
            work[key]["principal"] = inquiry.read(a, uid)["owner_id"]
    if a.role in FOLLOW:
        for c in cover.open_items(a).filter(principal_id=a.id):
            uid = str(c.inquiry)
            add(
                uid,
                1,
                "waiting",
                c.scope["reference"]
                + " · "
                + (
                    "等待" + c.worker.name + "接手代办"
                    if c.job.pending_id
                    else c.worker.name + "代办，返岗可接回"
                ),
                "/inquiries/" + uid,
                iso(c.job.due_at),
                c.job.owner.name,
                "cover:" + str(c.job.version),
            )
    items = sorted(
        work.values(),
        key=lambda x: (
            x["state"] == "done",
            not x["late"],
            x["state"] == "waiting",
            x["due"] or "z",
            x["rank"],
            x["key"],
        ),
    )
    return dict(
        actor=a.id, role=a.role, version=a.authority, at=iso(a.at), items=items, decisions=decisions_open
    )
