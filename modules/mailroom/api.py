# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Evidence lookup is scoped both by the owning office and by source classification."""

from collections import Counter
from functools import lru_cache
from uuid import UUID

from django.conf import settings
from django.db.models import Prefetch, Q

from core.contracts import (
    Change,
    Column,
    COST,
    Edit,
    FOLLOW,
    Input,
    Plan,
    PROCURE,
    READ,
    Text,
    Topic,
    allowed,
    found,
    iso,
    require,
)
from . import mailbox as mailbox, analysis as analysis
from .message import digest, extract, headers, thread
from .models import Document, Link, Part


class Attach(Input):
    inquiry: UUID
    filename: Text
    reason: Text


class Unlink(Edit):
    pass


@lru_cache(maxsize=50)
def _parse(raw, internal, rate_mailbox):
    return headers(raw, internal, rate_mailbox)


def _permitted_slots(a, *, self_buy=False):
    # Files in the training inbox are individually authorized by checksum, team and clock.
    if a.team != settings.GX_BATCH_TEAM:
        return
    active = mailbox.configured(a)
    history = getattr(settings, "GX_HISTORICAL_REPLIES", ())
    for name, sha in settings.GX_MAIL_BATCH.items():
        rate = name in settings.GX_RATE_FILES
        if rate and not (active and settings.GX_MR_RATES):
            continue
        if name in settings.GX_HIDDEN or (active and not rate and name not in history):
            continue
        raw = (settings.GX_SOURCE_DIR / name).read_bytes()
        require(digest(raw) == sha, "演练原件指纹不符。")
        msg, info = _parse(raw, settings.GX_DOMAIN, settings.GX_BUY_MAILBOX)
        if active and info["category"] != ("supplier" if rate else "reply"):
            continue
        if info["received_at"] > a.at:
            continue
        if not (self_buy and info["category"] == "supplier") and a.role not in (
            PROCURE if info["category"] == "supplier" else FOLLOW
        ):
            continue
        yield name, raw, msg, info


def available(a, *, self_buy=False):
    return [
        {
            "name": name,
            "at": iso(info["received_at"]),
            "title": info["subject"],
            "category": info["category"],
        }
        for name, _, _, info in _permitted_slots(a, self_buy=self_buy)
    ]


def inventory(a, uid):
    """A closed training batch. Directory, office permit and live original links must agree."""
    allowed(a.role in COST)
    if not (a.team == settings.GX_BATCH_TEAM and mailbox.configured(a) and settings.GX_MR_RATES):
        return None
    files = settings.GX_RATE_FILES
    if (
        not files
        or files & set(settings.GX_HIDDEN)
        or {p.name for p in settings.GX_SOURCE_DIR.glob("MR-*.eml")} != set(files)
    ):
        return None
    required = set()
    for name in files:
        try:
            raw = (settings.GX_SOURCE_DIR / name).read_bytes()
        except OSError:
            return None
        sha = digest(raw)
        if settings.GX_MAIL_BATCH.get(name) != sha:
            return None
        _, info = _parse(raw, settings.GX_DOMAIN, settings.GX_BUY_MAILBOX)
        parent, inconsistent = thread(raw)
        if info["category"] != "supplier" or info["received_at"] > a.at or inconsistent:
            return None
        if not parent:
            if sha in required:
                return None
            required.add(sha)
    linked = [
        (link.document.sha, str(link.pk), link.version)
        for link in _visible(a).filter(inquiry=uid, active=True, document__sha__in=required)
    ]
    if Counter(k for k, *_ in linked) != Counter(required):
        return None
    return linked


def approval_revision(a, *, offers_only=False):
    """Opaque office policy version. Never disclose filenames or unlinked supplier data."""
    import json

    active = mailbox.configured(a)
    # A signed return covers the original offers. Optional replies are re-read and
    # signed separately in its preview. All other checks use the entire grant.
    replies = set()
    if offers_only and active:
        allowed(a.role in PROCURE)
        for name, raw, _, info in _permitted_slots(a):
            parent, invalid = thread(raw)
            if info["category"] == "supplier" and parent and not invalid:
                replies.add(name)
    grants = sorted(
        (name, sha)
        for name, sha in settings.GX_MAIL_BATCH.items()
        if name not in settings.GX_HIDDEN
        and name not in replies
        and (name in settings.GX_RATE_FILES) == active
    )
    return digest(json.dumps([a.team, active, settings.GX_MR_RATES, grants]).encode())


def unlinked_rates(a, linked, *, self_buy=False):
    """Use the same approved batch for a qualified buyer or a personal self-service preview."""
    allowed(a.role in PROCURE or self_buy)
    for name, raw, msg, info in _permitted_slots(a, self_buy=self_buy):
        if info["category"] != "supplier" or digest(raw) in linked:
            continue
        yield dict(
            id=None,
            version=0,
            filename=name,
            sha=digest(raw),
            sender=info["sender"],
            subject=info["subject"],
            received_at=iso(info["received_at"]),
            category="supplier",
            message_id=info["mime_id"],
            reply_to=thread(raw)[0],
            body=extract(msg)[0],
        )


def _visible(a):
    allowed(a.role in READ)
    links = (
        Link.objects.filter(document__team_id=a.team)
        .exclude(document__category="restricted")
        .select_related("document")
    )
    if a.role not in COST:
        links = links.exclude(document__category="supplier")
    elif mailbox.configured(a):
        allowed_rates = [
            settings.GX_MAIL_BATCH[name]
            for name in settings.GX_RATE_FILES
            if name in settings.GX_MAIL_BATCH
            and a.team == settings.GX_BATCH_TEAM
            and settings.GX_MR_RATES
            and name not in settings.GX_HIDDEN
        ]
        links = links.filter(~Q(document__category="supplier") | Q(document__sha__in=allowed_rates))
    return links


def _record(link):
    d = link.document
    return dict(
        id=str(link.id),
        inquiry=str(link.inquiry),
        version=link.version,
        active=link.active,
        document=str(d.id),
        filename=d.filename,
        sha=d.sha,
        category=d.category,
        root=d.root,
        sender=d.sender,
        received_at=iso(d.received_at),
        subject=d.subject,
        message_id=d.mime_id,
    )


def rows(a, pk):
    require(pk is not None, "请指定一笔询价。")
    links = (
        _visible(a)
        .filter(inquiry=pk, active=True)
        .prefetch_related(
            Prefetch("document__parts", queryset=Part.objects.defer("raw").order_by("position"))
        )
    )
    links = list(links.order_by("document__received_at", "id"))
    # Each version increments once per link/unlink. Count inactive links as well
    # so removing a conflicting reply cannot resurrect an old decision.
    parents = {}
    notices = {}
    local = Counter(link.document.mime_id for link in links if link.document.category != "supplier")
    for link in links:
        d = link.document
        require(digest(bytes(d.raw)) == d.sha, "原件指纹不符，请暂停办理并核复。")
        if d.category != "client":
            continue
        parent, inconsistent = thread(bytes(d.raw))
        parents[link.pk] = parent
        if inconsistent or (parent and (local[parent] != 1 or d.mime_id == parent)):
            notices[link.pk] = "无法从本票原件核实直接回复关系，请核对发件人和本次原话。"
    revisions = Counter()
    if any(link.document.category == "supplier" for link in links):
        withdrawn = _visible(a).filter(inquiry=pk, active=False, document__category="supplier")
        for relation in [*links, *withdrawn]:
            d = relation.document
            if d.category == "supplier" and (parent := thread(bytes(d.raw))[0]):
                parents[relation.pk] = parent
                revisions[d.sender, parent] += relation.version
    return [
        _record(link)
        | {
            "reply_to": parents.get(link.pk),
            "thread_notice": notices.get(link.pk, ""),
            "reply_revision": revisions[link.document.sender, link.document.mime_id],
            "body": link.document.body,
            "parts": [
                {"number": p.position, "name": p.filename, "type": p.mime, "sha": p.sha, "text": p.text}
                for p in link.document.parts.all()
            ],
        }
        for link in links
    ]


def read(a, pk, *, active=True):
    link = found(_visible(a).filter(pk=pk).first())
    if active:
        found(link if link.active else None)
    return _record(link)


def original(a, pk, position):
    link = found(_visible(a).filter(pk=pk).first())
    d = link.document if not position else found(link.document.parts.filter(position=position).first())
    raw = bytes(d.raw)
    require(digest(raw) == d.sha, "原件校验失败。")
    return raw, d.filename, d.sha


def link(a, p, *, self_buy=False):
    item = found(next((i for i in _permitted_slots(a, self_buy=self_buy) if i[0] == p.filename), None))
    name, raw, msg, info = item
    sha = digest(raw)
    doc = Document.objects.filter(team_id=a.team, sha=sha).first()
    previous = Link.objects.filter(document=doc, inquiry=p.inquiry).first() if doc else None
    require(not previous or not previous.active, "此原件已关联，无需重复办理。")
    impact = {
        "inquiry": str(p.inquiry),
        "filename": name,
        "sha": sha,
        "category": info["category"],
        "received_at": iso(info["received_at"]),
        "link_version": previous.version if previous else 0,
    }

    def apply():
        d = doc
        if d is None:
            body, parts = extract(msg)
            d = Document.objects.create(
                team_id=a.team, sha=sha, filename=name, raw=raw, body=body, **info
            )
            Part.objects.bulk_create([Part(document=d, **part) for part in parts])
        relation = previous or Link(document=d, inquiry=p.inquiry)
        before = _record(relation) if previous else {}
        if previous:
            relation.version += 1
        relation.active = True
        relation.save()
        return [
            Change(
                "link",
                str(relation.id),
                relation.version,
                before,
                _record(relation),
                sha,
                p.reason,
                d.received_at,
            )
        ]

    return Plan("关联离线原件", impact, apply)


def unlink(a, p, *, self_buy=False):
    relation = found(_visible(a).filter(pk=p.id, active=True).first())
    allowed(
        (self_buy and relation.document.category == "supplier")
        or a.role in (PROCURE if relation.document.category == "supplier" else FOLLOW)
    )
    require(relation.version == p.version)
    before = _record(relation)

    def apply():
        relation.active = False
        relation.version += 1
        relation.save(update_fields=["active", "version"])
        return [
            Change(
                "link",
                str(relation.id),
                relation.version,
                before,
                _record(relation),
                relation.document.sha,
                p.reason,
            )
        ]

    return Plan("解除错配，保留原件与历史", before, apply)


def topic(project):
    return Topic(
        "mail",
        "原件",
        "每行代表一份当前关联，转发根标识和附件字节指纹分别保存。",
        "sources",
        {
            k: Column(v)
            for k, v in zip(
                "id inquiry version active document filename sha category root sender received_at subject message_id reply_to thread_notice reply_revision body parts".split(),
                "关联标识 询价 版本 是否有效 原件标识 文件名 指纹 分类 根消息 发件人 到件时刻 主题 消息标识 直接回复对象 关联核对 补证修订 正文 附件".split(),
                strict=True,
            )
        },
        READ,
        project,
        ("mail.link", "mail.unlink"),
    )


def bind(a, inquiry, document, reason):
    previous = Link.objects.filter(
        document_id=document, inquiry=inquiry, document__team_id=a.team
    ).first()
    before = _record(previous) if previous else {}
    relation = mailbox.attach(a, inquiry, document)
    return Change(
        "link",
        str(relation.pk),
        relation.version,
        before,
        _record(relation),
        relation.document.sha,
        reason,
        relation.document.received_at,
    )
