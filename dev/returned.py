# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Create a fresh fictional office at the instant two rechecks were handed back."""

from base64 import b64encode
from datetime import timedelta
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import make_msgid
from django.conf import settings
from django.contrib.auth.models import Permission
from django.db import transaction
from django.utils import timezone

from core.access import principal
from core.contracts import SHANGHAI, iso
from core.models import Team
from runtime import intake, operations
from .journey import review, row
from .scenario import act, clock


def read(person, topic, **params):
    with principal(person.user) as a:
        return operations.query(a, {"topic": topic, **params})["rows"]


def edit(item, reason, **params):
    return dict(id=item["id"], version=item["version"], reason=reason, **params)


def letter(subject, body, at, packing=False):
    msg = EmailMessage(policy=SMTP)
    msg["From"] = "he.cheng@lc-paper.example"
    msg["To"] = "inbound@air.example"
    msg["Subject"] = subject
    msg["Date"] = at
    msg["Message-ID"] = make_msgid(domain="exercise.example")
    msg.set_content(body)
    if packing:
        msg.add_attachment(b"TOTAL: 125 kg", maintype="text", subtype="plain", filename="weights.txt")
    return b64encode(msg.as_bytes()).decode()


@transaction.atomic
def office(people, *, live=False):
    """Fictional roles, approval and time only. No customer material, actions or model."""
    if not settings.GX_MR_RATES:
        raise ValueError("本次只支持获准的 12 月 29 日虚构运价。")
    now = timezone.now().astimezone(SHANGHAI) if live else clock("12:10", 24)
    if not clock("12:00", 14) <= now < clock("16:00", 28):
        raise ValueError("这批虚构运价不在演练窗口，请更换有效材料。")
    team = Team.objects.select_for_update().get(pk="SHA-A")
    if team.exercise_at != clock("10:30"):
        raise ValueError("只能从全新演练库建立本次协作。")
    team.exercise_at = None if live else now
    team.save(update_fields=["exercise_at"])
    buyer = people["zhou"]
    # This office designates a reviewer expressly. Checking freight is not a grant.
    buyer.user.user_permissions.add(
        Permission.objects.get(
            content_type__app_label="procurement",
            content_type__model="draftreview",
            codename="decide_draft",
        )
    )
    intake.configure("SHA-A", enabled=True, model=False, reason="单独的本地虚构练习，不接外部邮箱")

    return now


@transaction.atomic
def returned(people, *, live=False):
    """Only exercise data. Live uses the real clock, never a production mailbox or an LLM."""
    now = office(people, live=live)
    duty, seller, buyer = (people[k] for k in ("su", "lin", "zhou"))

    def deliver(subject, text, minutes, packing=False):
        at = now - timedelta(minutes=minutes)
        act(
            duty,
            "intake.import",
            dict(
                message=letter(subject, text, at, packing),
                received_at=iso(at),
                reason="核对演练客户来件",
            ),
        )

    deliver("询价 LC-184", "PVG 到 FRA。纸质笔记本，15 箱，毛重 120 kg。机场到机场，直达优先。", 9, True)
    deliver("Re: LC-184", "确认 LC-184 毛重 125 kg，体积 1.3 m³，2026-12-29 09:00 货好。", 8)
    (item,) = read(duty, "intake")
    origin, clarification = item["available"]
    choices = [
        dict(field=k, value=v, source="body", mode="manual", document=doc)
        for doc, fields in (
            (
                origin,
                dict(
                    route="PVG-FRA",
                    service="机场到机场",
                    cargo="纸质笔记本",
                    boxes="15",
                    preference="直达优先",
                ),
            ),
            (clarification, dict(gross_kg="125", volume_cbm="1.3", ready_at=iso(clock("09:00", 29)))),
        )
        for k, v in fields.items()
    ]
    uid = act(
        duty,
        "intake.confirm",
        edit(
            item,
            "客户澄清与装箱单一致",
            documents=item["available"],
            to=seller.pk,
            choices=choices,
            for_pricing=[c["field"] for c in choices if c["field"] != "preference"],
        ),
    )["object"]
    act(seller, "inquiry.accept", edit(row(seller, uid), "接手客户询价"))
    source = next(x for x in read(seller, "mail", object=uid) if x["document"] == origin)
    act(seller, "party.confirm", dict(inquiry=uid, link=source["id"], reason="核对联系人和付款依据"))
    review(seller, uid, source["id"], ["preference"])
    deliver("询价 LC-185", "请单独核对 LC-185，6 箱印刷品，60 kg。", 7)
    for c in "CAB":
        act(buyer, "mail.link", dict(inquiry=uid, filename=f"MR-{c}.eml", reason="归入本票已有回价"))

    def rates():
        return [r for r in read(buyer, "compare", object=uid) if r["eligible"]]

    def check_both():
        order = act(
            seller,
            "buy.request",
            edit(
                row(seller, uid),
                "请按当前计费重核价，不对外联系",
                to=buyer.pk,
                due_at=iso(now + timedelta(minutes=30)),
            ),
        )

        def respond(state, version):
            return act(
                buyer,
                "buy.respond",
                dict(id=order["object"], version=version, decision=state, reason="按原件复核本轮报价"),
            )

        accepted = respond("accept", order["version"])
        for rate in rates():
            act(buyer, "buy.check", edit(row(buyer, uid), "核对档位、费用和路径", link=rate["link"]))
        respond("return", accepted["version"])

    check_both()
    for rate in rates():
        act(
            seller,
            "draft.save",
            edit(
                row(seller, uid),
                "首轮内部测算",
                link=rate["link"],
                sale="868",
                valid_before=iso(clock("17:00", 28)),
            ),
        )
    deliver("更正 LC-184", "仅 LC-184 毛重更正为 245 kg。LC-185 不变。", 2)
    item = next(i for i in read(seller, "intake") if i["inquiry"] == uid)
    act(
        seller,
        "intake.confirm",
        edit(
            item,
            "只采信本票毛重",
            documents=item["available"],
            for_pricing=["gross_kg"],
            choices=[
                dict(
                    field="gross_kg",
                    value="245",
                    source="body",
                    mode="manual",
                    document=item["available"][-1],
                )
            ],
        ),
    )
    check_both()
    return uid
