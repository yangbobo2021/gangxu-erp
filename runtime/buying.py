# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Resolve the same commercial basis for queries, previews, decisions and drafts."""

from core.contracts import Action, PROCURE, found, require
from modules.inquiry import api as inquiry
from modules.mailroom import api as mail
from modules.parties import api as parties
from modules.procurement import api as procurement


def evaluate(a, pk):
    require(pk, "请先指定询价。")
    q = inquiry.read(a, pk)
    docs = mail.rows(a, pk)
    party = parties.state(a, q, docs)
    rates = procurement.compare(a, q, party, docs)
    return q, party, rates


def rows(a, pk):
    return evaluate(a, pk)[2]


def target(a, p):
    q, party, rates = evaluate(a, p.id)
    require(q["version"] == p.version)
    offer = found(next((r for r in rates if r["link"] == str(p.link)), None))
    require(offer["eligible"], "暂不能采用：" + "、".join(offer["issues"]))
    return q, party, offer


def check(a, p):
    q, _, offer = target(a, p)
    return procurement.check(a, p, q, offer)


def select(a, p):
    q, _, offer = target(a, p)
    return procurement.select(a, p, q, offer)


ACTIONS = (
    Action("buy.check", "核价", PROCURE, procurement.Decision, check, "仅核实本票当前版本的指定回价。"),
    Action(
        "buy.select",
        "选用方案",
        PROCURE,
        procurement.Decision,
        select,
        "只做内部选用。采购确认后也不发信、不订舱。",
    ),
)
