# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from core import queue
from core.contracts import Action, FOLLOW, found, require
from modules.inquiry import api as inquiry
from modules.mailroom import api as mail
from modules.parties import api as parties


def source(a, p):
    return found(next((d for d in mail.rows(a, p.id) if d["id"] == str(p.link)), None))


def verify(a, p):
    if p.suggestion:
        job = queue.get(a, p.suggestion)
        require(
            job.state == "ready"
            and job.intent == "extract"
            and job.scope.get("authority") == a.authority
            and str(job.inquiry) == str(p.id)
            and job.scope["link"] == str(p.link)
            and job.scope["version"] == p.version,
            "提议和当前询价版本不一致，请重新核对。",
        )
    docs = mail.rows(a, p.id)
    doc = found(next((d for d in docs if d["id"] == str(p.link)), None))
    current = inquiry.read(a, p.id)
    amendment = None
    if p.resume_pricing or (
        p.accept
        and (
            p.transfer_policy
            or doc["received_at"] != current["received_at"]
            or any(h["link"] == doc["id"] for h in current["holds"])
        )
    ):
        party = parties.state(a, current, docs)
        require(
            party["confirmed"] and "amend" in party["roles"] and doc["sender"] == party["sender"],
            "请核对本票客户联系人与更改授权。",
        )
        amendment = party["version"]
    return inquiry.verify(a, p, doc, docs, amendment=amendment)


ACTIONS = (
    Action(
        "inquiry.verify",
        "逐项核实",
        FOLLOW,
        inquiry.Verify,
        verify,
        "按原件采信、拒绝或修正，未核实的要求不能用于选价。",
    ),
    Action(
        "inquiry.reply",
        "登记历史回复",
        FOLLOW,
        inquiry.Reply,
        lambda a, p: inquiry.reply(a, p, source(a, p)),
        "仅记录已发生的实质回复，保留原截止和下次反馈时间。",
    ),
)
