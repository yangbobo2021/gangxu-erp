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
    buyer = people["zhou"]
    with principal(buyer.user) as actor:
        offers = {r["code"]: r for r in query(actor, {"topic": "compare", "object": uid})["rows"]}
    version = row(buyer, uid)["version"]
    for code in codes:
        offer = offers[code]
        data = {"id": uid, "version": version, "link": offer["link"], "reason": "逐项对照回价"}
        if not offer["checked"]:
            act(buyer, "buy.check", data)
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


def drafted(people, *, codes=("A-71", "B-29"), **options):
    uid, other = offered(people, **options)
    make_drafts(people, uid, codes=codes)
    return uid, other
