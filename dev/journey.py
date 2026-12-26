# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Chronological synthetic inputs. Every change goes through preview and commit."""

from core.access import principal
from runtime.operations import query
from .scenario import act, attach, clock, intake


def row(member, uid):
    with principal(member.user) as a:
        return query(a, {"topic": "inquiry", "object": str(uid)})["rows"][0]


def review(member, uid, link, fields, patch=None, **extra):
    return act(
        member,
        "inquiry.verify",
        {
            "id": uid,
            "version": row(member, uid)["version"],
            "link": link,
            "accept": fields,
            "reject": [],
            "patch": patch or {},
            "reason": "本人核对原文",
            "resolution": "以客户更正及随附的新装箱单为准" if patch else None,
            **extra,
        },
    )


def opening(people, *, reverse=False):
    su, lin = people["su"], people["lin"]
    uid = act(su, "inquiry.register", intake())["object"]
    origin = attach(su, uid, 1)["object"]
    for n in [2, 4, 3] if reverse else [2, 3, 4]:
        attach(su, uid, n)
    other = act(
        su,
        "inquiry.register",
        intake()
        | {
            "reference": "LC-185",
            "received_at": clock("09:25").isoformat(),
            "due_at": clock("11:45").isoformat(),
            "source": "05-LC185.eml",
            "to": None,
            "boxes": 6,
            "gross_kg": "60",
            "volume_cbm": "0.48",
            "preference": "待核",
            "ready_at": clock("00:00", 18).isoformat(),
        },
    )["object"]
    attach(su, other, 5)
    clock("10:35", advance=True)
    act(lin, "inquiry.accept", {"id": uid, "version": row(lin, uid)["version"], "reason": "接手首票"})
    act(lin, "party.confirm", {"inquiry": uid, "link": origin, "reason": "发件人及付款方有效"})
    review(
        lin,
        uid,
        origin,
        ["route", "service", "cargo", "boxes", "gross_kg", "volume_cbm", "ready_at", "preference"],
    )
    clock("10:40", advance=True)
    response = attach(lin, uid, 6)["object"]
    act(
        lin,
        "inquiry.reply",
        {
            "id": uid,
            "version": row(lin, uid)["version"],
            "link": response,
            "promise_due": clock("14:00").isoformat(),
            "reason": "核对回复时间与承诺",
        },
    )
    return uid, other


def offered(people, *, ordered=(7, 8, 9), reverse=False):
    uid, other = opening(people, reverse=reverse)
    clock("11:20", advance=True)
    for number in ordered:
        attach(people["zhou"], uid, number)
    return uid, other


def make_drafts(people, uid, *, codes=("A-71", "B-29")):
    """Run the practice checks. Return the pending assignment if pricing must wait for handback."""
    buyer = people["zhou"]
    with principal(buyer.user) as actor:
        work = query(actor, {"topic": "work"})["rows"]
        pending = next((r["id"] for r in work if r["kind"] == "help" and r["inquiry"] == str(uid)), None)
        offers = {r["code"]: r for r in query(actor, {"topic": "compare", "object": uid})["rows"]}
    version = row(buyer, uid)["version"]
    for code in codes:
        offer = offers[code]
        data = {"id": uid, "version": version, "link": offer["link"], "reason": "逐项对照回价"}
        if not offer["checked"]:
            act(buyer, "buy.check", data)
        if pending:
            continue
        act(
            people["lin"],
            "draft.save",
            data
            | {
                "sale": "868.00",
                "valid_before": clock("16:00", 15).isoformat(),
                "reason": "内部核对售价及利润",
            },
        )
    return pending


def drafted(people, *, codes=("A-71", "B-29"), **options):
    uid, other = offered(people, **options)
    make_drafts(people, uid, codes=codes)
    return uid, other


CHECKPOINTS = (
    "empty",
    "returned",
    "inquiry",
    "rates",
    "drafts",
    "changed",
    "revised",
    "restricted",
    "proven",
    "selected",
)


def checkpoint(people, stage):
    """Advance a new training database to one moment via the same user actions as the desk."""
    if stage not in CHECKPOINTS:
        raise ValueError(stage)
    if stage == "returned":
        from .returned import returned

        return returned(people, live=True)
    if stage == "empty":
        return
    if stage == "inquiry":
        return opening(people)
    if stage == "rates":
        return offered(people)
    uid, other = drafted(people)
    seller, buyer = people["lin"], people["zhou"]
    if stage != "drafts":
        clock("11:30", advance=True)
        doc = attach(seller, uid, 10)["object"]
        if stage != "changed":
            clock("11:40", advance=True)
            review(seller, uid, doc, ["gross_kg"], {"gross_kg": "245"})
            make_drafts(people, uid)
    if stage in ("restricted", "proven", "selected"):
        apply_limit(people, uid)
    if stage in ("proven", "selected"):
        clock("12:09", advance=True)
        attach(buyer, uid, 12)
    if stage == "selected":
        make_drafts(people, uid, codes=("B-29",))
        with principal(buyer.user) as a:
            drafts = query(a, {"topic": "drafts", "object": uid})["rows"]
        (only,) = (d for d in drafts if d["current"])
        act(
            buyer,
            "buy.select",
            {
                "id": uid,
                "version": row(buyer, uid)["version"],
                "link": only["link"],
                "draft": only["id"],
                "draft_version": only["version"],
                "reason": "直飞证明和本批条件相符，仅内部选用乙",
            },
        )
    return uid, other


def apply_limit(people, uid):
    clock("12:00", advance=True)
    seller = people["lin"]
    limit = attach(seller, uid, 11)["object"]
    return review(
        seller,
        uid,
        limit,
        ["preference"],
        {"preference": "从 PVG 到 FRA 全程禁止中转，不接受中途转运"},
        transfer_policy="no_transfer",
        resolution="核对本次全程要求",
    )
