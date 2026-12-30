# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Join the mail and inquiry actions in one local unit of work."""

from core.contracts import Plan, require
from modules.procurement.api import helpdesk, office
from . import buying
from modules.inquiry import api as inquiry
from modules.mailroom import api as mail


def link(a, p):
    q = inquiry.read(a, p.inquiry)
    grant = office.self_grant(a) if q["owner_id"] == a.id else None
    plan = mail.link(a, p, self_buy=bool(grant))
    if grant:
        plan.impact["self_grant"] = grant
    if plan.impact["category"] == "supplier":
        h = helpdesk.active(a).filter(inquiry=p.inquiry).first()
        if h and h.scope.get("fixed"):
            facts, docs, party, rates = buying._estimate(a, p.inquiry)
            supplements = buying.batch(a, facts, party, rates, docs)[2]
            require(
                h.job.state == "accepted"
                and a.id == h.job.owner_id
                and a.at < h.job.due_at
                and h.basis == q["basis"]
                and not q["holds"]
                and h.scope.get("boundary") == mail.approval_revision(a)
                and any(
                    r["parent_link"] in h.scope["fixed"]
                    and r["sha"] == plan.impact["sha"]
                    and r["matches"]
                    for r in supplements
                ),
                "仅可关联本次受托回价的匹配补证。",
            )
    moved = plan.impact["category"] == "client" and any(
        d["category"] == "client" for d in mail.rows(a, p.inquiry)
    )

    def apply():
        group = plan.apply()
        if moved:
            item = next(d for d in mail.rows(a, p.inquiry) if d["id"] == group[0].object)
            group += inquiry.change_received(a, p.inquiry, item)
        return group

    return Plan(
        plan.title,
        plan.impact
        | {
            "reference": q["reference"],
            "version": q["version"],
            "effect": (
                "暂停本票受影响的旧依据，迟到或无关来件仅留档"
                if moved
                else "按当前材料重查可用性，未核价或订舱"
                if plan.impact["category"] == "supplier"
                else "关联原件"
            ),
        },
        apply,
    )


def unlink(a, p):
    relation = mail.read(a, p.id)
    owner = inquiry.read(a, relation["inquiry"])["owner_id"]
    grant = office.self_grant(a) if owner == a.id else None
    plan = mail.unlink(a, p, self_buy=bool(grant))
    if grant:
        plan.impact["self_grant"] = grant
    ref = plan.impact["inquiry"]
    q = inquiry.read(a, ref)
    h = helpdesk.active(a).filter(inquiry=ref).first()
    if h and h.scope.get("fixed"):
        require(
            not any(d["id"] == str(p.id) and d["category"] == "supplier" for d in mail.rows(a, ref)),
            "请先退回本次指定范围的委托再纠正原件。",
        )

    def apply():
        return (
            plan.apply()
            + inquiry.remove_basis(a, ref, str(p.id), p.reason)
            + inquiry.demands.unbind(a, p.id, p.reason)
        )

    return Plan(
        plan.title, plan.impact | {"inquiry_version": q["version"], "effect": "关联依据需重核"}, apply
    )
