# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Rebuild pending work from the authoritative records and the last committed check.
An alert is a projection, never a second copy of the business task.
"""

from datetime import datetime, timedelta

from core import access, jobs
from core.contracts import Column, Change, FOLLOW, FINANCE, BUY, LEAD, Topic, iso
from modules.inquiry import api as inquiry
from modules.mailroom.api import mailbox
from modules.procurement.api import helpdesk, reviews, cover

INTERVAL = timedelta(minutes=30)
PURPOSES = {
    "finance": "受限资料核对",
    "unmatched": "签收单核对",
    "escalation": "请安排有权核对人",
    "inquiry": "来件待核",
}


def _task(kind, uid, reference, purpose, row, related=None):
    return dict(
        kind=kind,
        id=str(uid),
        reference=reference,
        purpose=purpose,
        inquiry=related,
        version=row["version"],
        owner_id=row["owner_id"],
        owner=row["owner"],
        pending_id=row["pending_id"],
        pending=row["pending"],
        due_at=row["due_at"],
        next_check=row["next_check"],
        state=row["state"],
        opened=row["received_at"],
        follow_at=row["next_check"] if row["state"] == "waiting" else None,
    )


def reply_deadline(row):
    """Same operative deadline on a selected inquiry and on the personal work list."""
    deadlines = [] if row.get("replied_at") else [row["due_at"]]
    if row.get("promise_due"):
        deadlines.append(row["promise_due"])
    return min(deadlines, default=None)


def _current(a):
    pending = {}
    for d in inquiry.demands.outstanding(a):
        r = jobs.details(d.job)
        if d.inquiry_id:
            pending[str(d.inquiry_id)] = r
            continue
        yield _task(
            "demand", d.id, d.reference if d.job.purpose == "inquiry" else "", PURPOSES[d.job.purpose], r
        )
    sources = inquiry.demands.origins(a)
    for q in inquiry.all_rows(a):
        extra = pending.get(q["id"])
        due = reply_deadline(q)
        if not due and not extra and not q["pending_id"]:
            continue
        label = "首次实质回复" if not q["replied_at"] else "承诺反馈"
        base = q["replied_at"] or q["received_at"]
        checkpoint = datetime.fromisoformat(base) + INTERVAL
        if extra:
            label = "补件待核 · " + label
            checkpoint = min(checkpoint, datetime.fromisoformat(extra["next_check"]))
        r = dict(
            q,
            due_at=due or q["due_at"],
            next_check=iso(checkpoint),
            state="pending" if q["pending_id"] else "open",
        )
        task = _task("inquiry", q["id"], q["reference"], label, r, q["id"])
        if extra and extra["state"] == "waiting":
            task["follow_at"] = extra["next_check"]
        if q["id"] in sources and not q["replied_at"]:
            task["origin"] = "demand:" + sources[q["id"]]
        yield task
    for c in cover.open_items(a):
        yield _task(
            "cover", c.pk, c.scope["reference"], "限时代办提请核价", jobs.details(c.job), str(c.inquiry)
        )
    for h in helpdesk.active(a):
        yield _task(
            "help", h.job_id, h.scope["reference"], "核对已有运价", jobs.details(h.job), str(h.inquiry)
        )
    for r in reviews.active(a):
        yield _task(
            "draft_review",
            r.job_id,
            r.scope["reference"],
            f"内部选用 · {r.scope['code']} 第 {r.scope['sequence']} 版",
            jobs.details(r.job),
            str(r.inquiry),
        )
    for gap in mailbox.missing(a):
        deadline = iso(gap.expected_at)
        yield _task(
            "gap",
            gap.pk,
            "",
            "补收缺件",
            dict(
                version=gap.version,
                owner_id=gap.owner_id,
                owner=gap.owner.name,
                pending_id=None,
                pending=None,
                due_at=deadline,
                next_check=deadline,
                state="missing",
                received_at=iso(gap.observed_at),
            ),
        )


def _schedule(a, last):
    roster = {m["id"]: m for m in access.colleagues(a)}
    supervisor = next((m for m in roster.values() if m["role"] == LEAD), None)
    for item in _current(a):
        key = item.pop("origin", item["kind"] + ":" + item["id"])
        previous = last.get(key)
        prior = previous.after if previous else {}
        due = datetime.fromisoformat(item["due_at"])
        anchor = item["next_check"]
        check = min(datetime.fromisoformat(anchor), due)
        if (
            prior.get("anchor") == anchor
            and prior.get("due_at") == item["due_at"]
            and prior.get("next_check")
        ):
            check = datetime.fromisoformat(prior["next_check"])
        role = roster.get(item["owner_id"], {}).get("role")
        if item["purpose"] in {PURPOSES["finance"], PURPOSES["escalation"]}:
            qualified = role == FINANCE
        elif item["kind"] == "cover" and item["state"] == "accepted":
            qualified = role == "ops"
        elif item["kind"] in ("help", "draft_review") and item["state"] == "accepted":
            qualified = role in {LEAD, BUY}
        else:
            qualified = role in FOLLOW
        if not qualified and supervisor:
            item.update(owner_id=supervisor["id"], owner=supervisor["name"], state="exception")
            if prior.get("state") != "exception":
                check = min(check, a.at)
        current = (
            prior.get("owner_id") == item["owner_id"]
            and prior.get("anchor") == anchor
            and prior.get("due_at") == item["due_at"]
        )
        if not current and a.at >= due:
            check = min(a.at, check)
        # Rolling a system check forward cannot erase a person's chosen follow-up.
        follow = item["follow_at"]
        item.update(
            follow_due=bool(follow and datetime.fromisoformat(follow) <= a.at),
            next_check=iso(check),
            late=a.at >= due,
            level=prior.get("level", "") if current else "",
            escalation=prior.get("escalation") if current else None,
            last_check=prior.get("last_check"),
            receipt=str(previous.receipt_id) if previous else None,
        )
        yield key, item, anchor, check, supervisor


def tick(team):
    # Use the same short office transaction as handovers and stoppages. No model or network.
    with access.receiver(team, install=True) as a:
        last = access.last_reviews(a)
        changes = reviews.return_revoked(a)
        for c in cover.open_items(a):
            q = inquiry.read(a, c.inquiry)
            if a.at >= c.job.due_at or not cover.authorized(a, c, q):
                changes.append(
                    cover.back(
                        a,
                        c,
                        access.colleague(a, q["owner_id"]),
                        "代办期满或资格及依据变化，交还对客主责",
                    )
                )
        for key, item, anchor, check, supervisor in _schedule(a, last):
            prev = last.pop(key, None)
            if check > a.at:
                continue
            overdue = item["late"] or item["state"] == "exception"
            escalation = supervisor["id"] if overdue and supervisor else None
            after = a.at + INTERVAL
            if not item["late"]:
                after = min(after, datetime.fromisoformat(item["due_at"]))
            result = item | dict(
                anchor=anchor,
                level="升级" if overdue else "提醒",
                escalation=escalation,
                last_check=iso(a.at),
                checkpoint=iso(check),
                next_check=iso(after),
            )
            changes.append(
                Change(
                    "review",
                    key,
                    prev.version + 1 if prev else 1,
                    prev.after if prev else {},
                    result,
                    key,
                    "逾期或主责异常，提醒主管" if overdue else "待办未结，继续复查",
                )
            )
        for key, prev in last.items():
            if prev.after.get("next_check"):
                changes.append(
                    Change(
                        "review",
                        key,
                        prev.version + 1,
                        prev.after,
                        dict(level="结束", next_check=None, last_check=iso(a.at)),
                        key,
                        "当前事项已办结或由关联询价继续跟进",
                    )
                )
        if changes:
            access.received(a, "review", changes)
        return len(changes)


def scheduled(a):
    return [item for _, item, *_ in _schedule(a, access.last_reviews(a))]


def decision_clocks(a, schedule=None):
    """Project only the clocks for a named party, even after transferring responsibility."""
    ids = {str(r.job_id) for r in reviews.active(a) if a.id in (r.requester_id, r.reviewer_id)}
    return {
        item["id"]: {"next_check": item["next_check"], "level": item["level"]}
        for item in (scheduled(a) if schedule is None else schedule)
        if (item["kind"] == "draft_review" and item["id"] in ids)
        or (item["kind"] == "inquiry" and item["owner_id"] == a.id)
    }


def rows(a, pk=None, *, schedule=None):
    items = []
    for item in scheduled(a) if schedule is None else schedule:
        if pk and item["id"] != str(pk):
            continue
        if a.id not in (item["owner_id"], item["pending_id"], item["escalation"]):
            continue
        if a.role == FINANCE and item["purpose"] != PURPOSES["finance"]:
            continue
        if a.role == BUY and item["kind"] not in ("help", "draft_review"):
            continue
        if item["kind"] in ("help", "draft_review") and a.role not in {LEAD, BUY, "sales"}:
            continue
        items.append(item)
    return sorted(items, key=lambda t: (not t["late"], not t["follow_due"], t["due_at"], t["id"]))


NAMES = "kind id reference purpose inquiry version owner_id owner pending_id pending due_at next_check state opened late level escalation last_check receipt follow_at follow_due"
LABELS = "类别 标识 客户参考 事项 关联询价 版本 主责编号 主责 待接人编号 待接人 期限 系统复查时间 状态 起点 已到期 提醒 主管编号 上次系统检查 回执 人工跟进时间 跟进已到时"
TOPIC = Topic(
    "work",
    "我的待办",
    "仅本人负责、待接和需本人跟进的升级事项，按上海时间。",
    "work",
    {k: Column(t) for k, t in zip(NAMES.split(), LABELS.split(), strict=True)},
    FOLLOW | {BUY, FINANCE},
    rows,
)
