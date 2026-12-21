# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
import re
from uuid import UUID

from core.contracts import Change, Column, FOLLOW, LEAD, Plan, Input, Text, Topic, allowed, iso, require
from .models import Account, Agreement, Contact, Verification


class Confirm(Input):
    inquiry: UUID
    link: UUID
    reason: Text


def correspondent(a, sender):
    """Only a unique, active enterprise address can nominate a customer."""
    matches = (
        list(
            Contact.objects.select_related("account").filter(
                account__team_id=a.team,
                address__iexact=sender,
                enabled=True,
            )[:2]
        )
        if sender
        else []
    )
    if len(matches) != 1:
        return {}
    c = matches[0]
    return dict(
        customer_code=c.account.code,
        customer=c.account.name,
        contact=c.name,
        sender=c.address,
        roles=c.roles,
    )


def inspect(a, q, docs, link_id=None):
    account = Account.objects.filter(team_id=a.team, code=q["customer_code"], name=q["customer"]).first()
    issues = []
    clients = [
        m
        for m in docs
        if m["category"] == "client"
        and re.search(
            r"(?<![\w-])" + re.escape(q["reference"]) + r"(?![A-Za-z0-9_-])",
            m["body"] + "\n" + m.get("subject", ""),
            re.ASCII | re.I,
        )
    ]
    chosen = (
        next((m for m in clients if m["id"] == str(link_id)), None)
        if link_id
        else next(iter(clients), None)
    )
    contact = None
    if not account:
        issues.append("核实客户编号和登记名称")
    if chosen and account:
        contact = Contact.objects.filter(
            account=account,
            name=q["contact"],
            address__iexact=chosen["sender"],
            enabled=True,
            roles__contains=["inquire"],
        ).first()
    if not contact:
        issues.append("核实本票原件及联系人询价授权")
    terms = None
    if account:
        pool = Agreement.objects.filter(
            account=account,
            payer__team_id=a.team,
            start__lte=a.at,
            until__gt=a.at,
            scope__in=("", q["reference"]),
        ).select_related("payer")
        scoped = [v for v in pool if v.scope] or list(pool)
        terms = scoped[0] if len(scoped) == 1 else None
    if terms is None:
        issues.append("付款依据已失效、缺失或存在歧义")
    return dict(
        inquiry=q["id"],
        customer=q["customer_code"],
        contact=q["contact"],
        roles=contact.roles if contact else [],
        sender=chosen["sender"] if chosen else None,
        link=chosen["id"] if chosen else None,
        link_version=chosen["version"] if chosen else None,
        payer=terms.payer.code if terms else None,
        basis=terms.basis if terms else None,
        agreement=terms.version if terms else None,
        until=iso(terms.until) if terms else None,
        scope=(terms.scope or "客户通用") if terms else None,
        issues=issues,
    )


def state(a, q, docs):
    stored = Verification.objects.filter(team_id=a.team, inquiry=q["id"]).first()
    proof = inspect(a, q, docs, stored.proof["link"] if stored else None)
    if stored and not proof["link"]:
        proof = inspect(a, q, docs)
    return proof | {
        "version": stored.version if stored else 0,
        "owner": q["owner"],
        "confirmed": bool(stored and not proof["issues"] and stored.proof == proof),
    }


def confirm(a, p, q, docs):
    allowed(a.id == q["owner_id"] or a.role == LEAD)
    proof = inspect(a, q, docs, p.link)
    require(not proof["issues"], "、".join(proof["issues"]))
    prior = Verification.objects.filter(team_id=a.team, inquiry=p.inquiry).first()
    require(not prior or prior.proof != proof, "当前身份和约定已核实。")
    before = prior.proof if prior else {}

    def apply():
        row = prior or Verification(team_id=a.team, inquiry=p.inquiry)
        row.proof = proof
        if prior:
            row.version += 1
        row.save()
        return [Change("party", q["id"], row.version, before, proof, str(p.link), p.reason)]

    return Plan(
        "核实身份与付款方",
        proof | {"version": q["version"], "party_version": prior.version if prior else 0},
        apply,
    )


def topic(rows):
    keys = "inquiry customer contact roles sender link link_version payer basis agreement until scope issues version owner confirmed"
    labels = "询价 客户 联系人 身份 发件人 原件 原件版本 付款人 核实依据 约定版本 有效截止 适用范围 待核项 核实版 跟进人 是否已核实"
    return Topic(
        "party",
        "客户与付款方",
        "核对当前询价的有效约定，不推定授信或接受委托。",
        "summary",
        {k: Column(v) for k, v in zip(keys.split(), labels.split(), strict=True)},
        FOLLOW,
        rows,
        ("party.confirm",),
    )
