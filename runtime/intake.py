# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Enterprise intake. Network calls run between short, grant-checked transactions."""

from base64 import b64decode
from binascii import Error
from hashlib import sha256

from pydantic import Field

from core import access
from core.contracts import Action, Input, Plan, Text, When, allowed, iso, require
from modules.inquiry.api import demands, pause_for_mail
from modules.mailroom.api import mailbox
from modules.parties.api import correspondent


def configure(team, *, enabled, model, reason="管理员更改隔离测试授权"):
    with access.receiver(team, install=True) as a:
        changes = mailbox.grant(a, enabled, model, reason)
        return access.received(a, "grant", changes)


def _receive(a, box, raw, arrived, **kwargs):
    changes, source = mailbox.accept(a, box, raw, arrived, **kwargs)
    if source:
        party = correspondent(a, source["sender"])
        changes += demands.receive(a, source, party, box.duty, pause_for_mail)
    return changes


class Import(Input):
    message: str = Field(min_length=4, max_length=2_700_000)
    received_at: When
    reason: Text


def manual(a, payload):
    b = mailbox.box(a)
    allowed(a.role in ("duty", "lead"))
    try:
        raw = b64decode(payload.message, validate=True)
    except (Error, ValueError):
        require(False, "请上传未修改的原始邮件。")
    require(0 < len(raw) <= 2_000_000 and payload.received_at <= a.at, "请核对原件大小和实际到件时刻。")
    digest = sha256(raw).hexdigest()
    return Plan(
        "人工补入原件",
        dict(
            sha=digest,
            received_at=iso(payload.received_at),
            duty=b.duty.name,
            grant=b.version,
            effect="保存独立到达，按原件核重。邮箱进度不变，不登记询价。",
        ),
        lambda: _receive(a, b, raw, payload.received_at, reason=payload.reason),
    )


ACTIONS = (
    Action(
        "intake.import",
        "人工补入原信",
        frozenset({"duty", "lead"}),
        Import,
        manual,
        "按实际到件时刻保留来源。不能覆盖已有原件或冒充邮箱同步。",
    ),
)


def authorized(team):
    with access.receiver(team) as a:
        b = mailbox.box(a)
        return b.version if b.enabled else None


def lost(team, grant, denied=False):
    with access.receiver(team) as a:
        b = mailbox.box(a)
        if b.enabled and b.version == grant:
            if denied:
                access.received(a, "grant", mailbox.grant(a, False, b.model, "收件权限失效，暂停取件"))
            else:
                mailbox.failed(a, "未能核对邮箱，最后清单之后的覆盖待核")
        return mailbox.coverage(a)


def collect(team, folder, grant=None):
    """Always compare UIDVALIDITY plus the whole UID list. Never jump past a hole."""
    with access.receiver(team) as a:
        b = mailbox.box(a)
        if not b.enabled or (grant and b.version != grant):
            return mailbox.coverage(a)
        grant = b.version
    try:
        epoch, keys = folder.inventory()
        with access.receiver(team) as a:
            b = mailbox.box(a)
            if not b.enabled or b.version != grant:
                return mailbox.coverage(a)
            changes, missing = mailbox.inventory(a, b, epoch, keys)
            if changes:
                access.received(a, "inventory", changes)
        for uid in missing:
            if authorized(team) != grant:
                return lost(team, grant)
            try:
                arrived, raw = folder.fetch(uid)
            except PermissionError:
                raise
            except OSError:
                continue
            with access.receiver(team) as a:
                b = mailbox.box(a)
                if not b.enabled or b.version != grant or b.epoch != epoch:
                    return mailbox.coverage(a)
                if arrived > a.at:
                    continue
                changes = _receive(a, b, raw, arrived, uid=uid)
                if changes:
                    access.received(a, "receive", changes)
        with access.receiver(team) as a:
            return mailbox.completed(a) if mailbox.box(a).version == grant else mailbox.coverage(a)
    except PermissionError:
        return lost(team, grant, denied=True)
    except OSError:
        return lost(team, grant)


def check_manual(a, payload):
    demands.check_manual(a, payload)


def handover(a, plan, payload):
    if not mailbox.configured(a):
        return plan
    linked = demands.visible(a).filter(inquiry_id=payload.id).select_related("job")
    versions = {str(d.id): d.job.version for d in linked}

    def apply():
        changes = plan.apply()
        return changes + demands.sync_inquiry(a, changes[0].after, payload.reason)

    return Plan(plan.title, plan.impact | {"jobs": versions}, apply)
