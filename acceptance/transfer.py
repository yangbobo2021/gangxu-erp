# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Build independent, synthetic incoming messages through the approved offline mailbox."""

from email.message import EmailMessage
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from django.test import override_settings

from core.access import principal
from dev.journey import offered, review
from dev.scenario import act, attach, clock
from runtime.operations import query


def revised(people):
    uid, other = offered(people)
    clock("11:30", advance=True)
    source = attach(people["lin"], uid, 10)["object"]
    clock("11:40", advance=True)
    review(people["lin"], uid, source, ["gross_kg"], {"gross_kg": "245"})
    return uid, other


def read(member, uid, topic):
    with principal(member.user) as actor:
        return query(actor, {"topic": topic, "object": uid})["rows"]


def incoming(
    member,
    uid,
    body,
    *,
    at="12:00",
    sender="he.cheng@lc-paper.example",
    subject="更新运输要求",
    parent=None,
    supplier=False,
    msg_id=None,
):
    doc = EmailMessage()
    doc["From"] = sender
    doc["To"] = ("rates" if supplier else "quotes") + "@cypress-forwarding.example"
    doc["Date"] = clock(at)
    doc["Subject"] = subject
    doc["Message-ID"] = msg_id or f"<{sha256(body.encode()).hexdigest()[:20]}@notice.example>"
    if parent:
        doc["In-Reply-To"] = parent
        doc["References"] = parent
    doc.set_content(body)
    raw = doc.as_bytes()
    name = "additional.eml"
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / name).write_bytes(raw)
        with override_settings(GX_SOURCE_DIR=root, GX_MAIL_BATCH={name: sha256(raw).hexdigest()}):
            return act(
                member, "mail.link", {"inquiry": uid, "filename": name, "reason": "补充本次材料"}
            )["object"]


def policy(member, uid, link, quote, mode="no_transfer"):
    return review(
        member,
        uid,
        link,
        ["preference"],
        {"preference": quote},
        transfer_policy=mode,
        resolution="与原文逐字核实",
    )


def detach(member, link, version=1):
    return act(member, "mail.unlink", {"id": link, "version": version, "reason": "归属有误，撤回核对"})
