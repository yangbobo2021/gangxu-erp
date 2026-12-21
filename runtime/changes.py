# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Join the mail and inquiry actions in one local unit of work."""

from core.contracts import Plan
from modules.inquiry import api as inquiry
from modules.mailroom import api as mail


def link(a, p):
    q = inquiry.read(a, p.inquiry)
    plan = mail.link(a, p)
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
    plan = mail.unlink(a, p)
    ref = plan.impact["inquiry"]
    q = inquiry.read(a, ref)

    def apply():
        return (
            plan.apply()
            + inquiry.remove_basis(a, ref, str(p.id), p.reason)
            + inquiry.demands.unbind(a, p.id, p.reason)
        )

    return Plan(
        plan.title, plan.impact | {"inquiry_version": q["version"], "effect": "关联依据需重核"}, apply
    )
