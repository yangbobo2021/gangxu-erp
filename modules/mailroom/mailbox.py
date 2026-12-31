# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""The channel book. A receipt of bytes never constitutes acceptance of a customer instruction."""

from contextvars import ContextVar
from datetime import timedelta
from functools import wraps
from uuid import uuid4

from django.utils import timezone

from core import jobs
from core.contracts import Change, FINANCE, FOLLOW, allowed, found, iso, require
from .decode import MAX_MESSAGE, decode
from .message import digest, thread
from . import custody
from .models import Arrival, Document, Link, Mailbox, Part, Reading


_reading = ContextVar("mailbox_read", default=(None, None))


def one_read(view):
    """One locked, read-only projection for one actor. Never decorate a command or model run."""

    @wraps(view)
    def read(a, *args, **kwargs):
        if _reading.get()[0] is a:
            return view(a, *args, **kwargs)
        token = _reading.set((a, _load(a)))
        try:
            return view(a, *args, **kwargs)
        finally:
            _reading.reset(token)

    return read


def _load(a):
    return Mailbox.objects.filter(team_id=a.team).select_related("duty").first()


def configured(a):
    actor, row = _reading.get()
    return row is not None if actor is a else Mailbox.objects.filter(team_id=a.team).exists()


def box(a):
    actor, row = _reading.get()
    return found(row if actor is a else _load(a))


def _grant(b):
    return dict(enabled=b.enabled, model=b.model, duty=b.duty.name, folder=b.folder, version=b.version)


def grant(a, enabled, model, reason):
    allowed(a.role == "receiver")
    b = Mailbox.objects.filter(team_id=a.team).first()
    prior = _grant(b) if b else {}
    if not b:
        b = Mailbox(team_id=a.team, duty=jobs.designated(a.team, "duty"))
    else:
        b.version += 1
    b.enabled, b.model = enabled, model
    if not enabled:
        b.problem = "渠道已暂停，重新授权后再核对"
    elif not prior.get("enabled"):
        b.problem = "等待重新清点邮箱"
    b.save()
    return [Change("mailbox", a.team, b.version, prior, _grant(b), "企业委托", reason)]


def _arrivals(a):
    return Arrival.objects.filter(team_id=a.team)


def coverage(a):
    b = box(a)
    known = _arrivals(a).filter(channel="imap")
    received = set(known.filter(epoch=b.epoch, document__isnull=False).values_list("uid", flat=True))
    gaps = list(known.filter(document=None).order_by("observed_at").values_list("epoch", "uid"))
    pending = [uid if epoch == b.epoch else f"{epoch}/{uid}" for epoch, uid in gaps]
    fresh = bool(
        b.enabled and not b.problem and b.observed_at and a.at < b.observed_at + timedelta(seconds=60)
    )
    return _grant(b) | dict(
        total=len(b.inventory) if b.observed_at else None,
        received=len(received.intersection(b.inventory)),
        manual=_arrivals(a).filter(channel="manual").count(),
        arrivals=_arrivals(a).filter(document__isnull=False).count(),
        gaps=pending,
        epoch=b.epoch,
        complete=bool(fresh and not gaps),
        current=fresh,
        observed_at=iso(b.observed_at),
        last_complete=iso(b.complete_at),
        problem=b.problem or ("" if fresh else "上次清点已过期，请核对最新来信。"),
    )


def _stamp(row):
    return dict(
        channel=row.channel,
        epoch=row.epoch,
        uid=row.uid,
        received_at=iso(row.received_at),
        observed_at=iso(row.observed_at),
        acquired_at=iso(row.acquired_at),
        owner=row.owner.name,
        expected_at=iso(row.expected_at),
        document=str(row.document_id or ""),
        canonical=str(row.canonical_id or ""),
        sha=row.document.sha if row.document_id else "",
        reason=row.reason,
    )


def inventory(a, b, epoch, uids):
    allowed(a.role == "receiver" and b.enabled)
    require(epoch and len(epoch) <= 40 and len(uids) == len(set(uids)), "收件清单异常。")
    previous = set(_arrivals(a).filter(channel="imap", epoch=epoch).values_list("uid", flat=True))
    changes = []
    for uid in uids:
        if uid in previous:
            continue
        row = Arrival.objects.create(
            team_id=a.team,
            channel="imap",
            epoch=epoch,
            uid=uid,
            observed_at=a.at,
            expected_at=a.at + timedelta(minutes=2),
            owner=b.duty,
            reason="已发现，等待获取原件",
        )
        changes.append(Change("arrival", str(row.id), 1, {}, _stamp(row), epoch, row.reason))
    if not b.epoch or b.epoch == epoch:
        b.problem = "" if previous <= set(uids) else "原渠道清单缩减，历史缺口请复核"
    else:
        b.problem = "邮箱标识改变，需按来源清单复核前后覆盖"
    b.epoch, b.inventory, b.observed_at = epoch, uids, a.at
    b.save(update_fields=["epoch", "inventory", "observed_at", "problem"])
    retrieved = set(
        _arrivals(a)
        .filter(channel="imap", epoch=epoch, document__isnull=False)
        .values_list("uid", flat=True)
    )
    return changes, [uid for uid in uids if uid not in retrieved]


def failed(a, problem):
    b = box(a)
    b.problem = problem
    b.save(update_fields=["problem"])


def completed(a):
    result = coverage(a)
    if result["complete"]:
        Mailbox.objects.filter(team_id=a.team).update(complete_at=a.at)
        result["last_complete"] = iso(a.at)
    return result


def _queue(a, b, doc, parsed):
    if doc.category == "restricted":
        return "isolated", "受限或无法确认可见范围，原件仅交授权人员核对。"
    if parsed["limits"] or doc.category != "client":
        return "manual", "材料不完整或转发归属待核，请手工核对。"
    if not b.model:
        return "off", "这封信没有启用 AI 读取，请对照原信和附件核实。"
    return "queued", "已收件，等待后台分析。"


def _quoted_copy(doc, parsed):
    if doc.category != "client":
        return None, None
    parent, bad = thread(bytes(doc.raw))
    if not parent or bad:
        return None, None
    previous = list(
        Document.objects.filter(
            team_id=doc.team_id, mime_id=parent, category="client", reading__isnull=False
        ).exclude(pk=doc.pk)[:2]
    )
    if len(previous) != 1:
        return None, None
    text = next((x["text"] for x in parsed["locations"] if x["key"] == "body"), "")
    prior = previous[0]
    return custody.duplicated(doc, prior, text), prior


def _prior_parts(doc):
    """Transient provenance for the current inquiry, never a cross-customer merger."""
    if doc.category != "client":
        return {}
    earlier = Part.objects.filter(
        document__team_id=doc.team_id,
        document__category="client",
        document__sender=doc.sender,
        document__reading__isnull=False,
        document__received_at__lt=doc.received_at,
        sha__in=doc.parts.values("sha"),
    )
    seen = {}
    for sha, key in earlier.values_list("sha", "document_id"):
        seen.setdefault(sha, set()).add(str(key))
    return {p.position: seen.get(p.sha, set()) for p in doc.parts.all()}


def accept(a, b, raw, arrived, *, uid=None, reason=""):
    require(0 < len(raw) <= MAX_MESSAGE and arrived <= a.at, "原件大小或到件时间不符合约定。")
    if uid:
        allowed(a.role == "receiver" and b.enabled)
        row = found(_arrivals(a).filter(channel="imap", epoch=b.epoch, uid=uid).first())
        if row.document_id:
            return [], None
        prior = _stamp(row)
        row.version += 1
    else:
        allowed(a.role in {"duty", "lead"})
        row = Arrival(
            team_id=a.team,
            channel="manual",
            epoch="local",
            uid=uuid4().hex,
            owner=b.duty,
            observed_at=a.at,
            expected_at=arrived + timedelta(minutes=30),
        )
        prior = {}
    sha = digest(raw)
    doc = Document.objects.filter(team_id=a.team, sha=sha).first()
    canonical = doc
    if doc:
        previous = _arrivals(a).filter(document=doc, canonical__isnull=False).first()
        if previous:
            canonical = previous.canonical
    parsed = None
    possible = None
    if not doc or not canonical or not Reading.objects.filter(document=canonical).exists():
        parsed = decode(raw)
        if doc is None:
            doc = Document.objects.create(
                team_id=a.team,
                raw=raw,
                received_at=arrived,
                filename=f"{sha[:12]}.eml",
                sha=sha,
                **parsed["info"],
            )
            Part.objects.bulk_create([Part(document=doc, **part) for part in parsed["parts"]])
        canonical = doc
        if parsed["forward"]:
            match = Document.objects.filter(
                team_id=a.team, sha=parsed["forward"], reading__isnull=False
            ).first()
            if match and match.category != "restricted":
                canonical = match
        else:
            verdict, prior_doc = _quoted_copy(doc, parsed)
            if verdict == "same":
                canonical = prior_doc
            if verdict == "review":
                possible = str(prior_doc.pk)
                parsed["limits"].append("引用内容不完整或有附言，请核实是否重复。")
    is_new = doc == canonical and parsed is not None
    row.document, row.canonical = doc, canonical
    row.received_at, row.acquired_at = arrived, timezone.now()
    row.reason = reason or ("只读渠道取得" if is_new else "原件或内嵌转发已取得，保留本次到达")
    row.save()
    events = [Change("arrival", str(row.pk), row.version, prior, _stamp(row), sha, row.reason, arrived)]
    if not is_new:
        return events, None
    state, detail = _queue(a, b, doc, parsed)
    reading = Reading.objects.create(
        document=doc,
        grant=b.version,
        state=state,
        detail=detail,
        locations=parsed["locations"],
        limits=parsed["limits"],
    )
    return events, dict(
        document=str(doc.id),
        sender=doc.sender,
        possible=possible,
        earlier_parts=_prior_parts(doc),
        sha=sha,
        subject=doc.subject,
        text=next((loc["text"] for loc in reading.locations if loc["key"] == "body"), ""),
        restricted=doc.category == "restricted",
        unmatched=parsed["unmatched"],
        limits=parsed["limits"],
        category=doc.category,
        received=arrived,
    )


def authorised_doc(a, pk):
    doc = found(Document.objects.filter(pk=pk, team_id=a.team, reading__isnull=False).first())
    allowed(a.role == FINANCE if doc.category == "restricted" else a.role in FOLLOW)
    return doc


def original(a, pk, position):
    doc = authorised_doc(a, pk)
    obj = doc if not position else found(doc.parts.filter(position=position).first())
    raw = bytes(obj.raw)
    require(digest(raw) == obj.sha, "原件指纹不符，暂停核实。")
    return raw, obj.filename, obj.sha


def replace_duty(a, member, new, reason):
    b = box(a)
    if b.duty_id != member:
        return []
    prior = _grant(b)
    b.duty = new
    b.version += 1
    b.save(update_fields=["duty", "version"])
    events = [Change("mailbox", a.team, b.version, prior, _grant(b), "值班转交", reason)]
    for row in _arrivals(a).filter(document=None, owner_id=member):
        before = _stamp(row)
        row.version += 1
        row.owner = new
        row.save(update_fields=["version", "owner"])
        events.append(
            Change("arrival", str(row.pk), row.version, before, _stamp(row), "缺件转交", reason)
        )
    return events


def evidence(a, item):
    from core.mandates import valid

    if item["sealed"]:
        return item | {"subject": "受限原件，等待有权人补证", "locations": [], "reading": {}}
    doc = authorised_doc(a, item["document"])
    r = doc.reading
    principal = r.scope.get("principal", {})
    grant = box(a)
    current = bool(
        principal
        and grant.enabled
        and grant.model
        and grant.version == r.grant
        and valid(a, principal["user"]) == principal
    )
    intact = digest(bytes(doc.raw)) == doc.sha and all(
        digest(bytes(part.raw)) == part.sha for part in doc.parts.all()
    )
    issues = list(item["issues"]) if intact else ["原件指纹不符，请暂停办理并核复"]
    # A shared file is displayed as evidence, never as an automatic instruction for another scope.
    arrivals = [
        _stamp(row)
        for row in _arrivals(a)
        .filter(canonical=doc)
        .select_related("document", "owner")
        .order_by("observed_at", "uid")
    ]
    return item | dict(
        subject=doc.subject,
        sender=doc.sender,
        sha=doc.sha,
        category=doc.category,
        intact=intact,
        issues=issues,
        original_body=doc.body if intact else "",
        locations=r.locations if intact else [],
        arrivals=arrivals,
        parts=[
            dict(number=p.position, mime=p.mime, name=p.filename, sha=p.sha) for p in doc.parts.all()
        ],
        reading=dict(
            version=r.version,
            state="stale" if r.state == "ready" and not current else r.state,
            detail="授权已变化，须从原件重新核实。" if r.state == "ready" and not current else r.detail,
            authority=dict(
                user=principal["user"],
                name=principal["name"],
                version=principal["version"],
                purpose=principal["purpose"],
                current=current,
            )
            if principal
            else {},
            result=r.result if intact and current else {},
            started=iso(r.started),
            finished=iso(r.finished),
            usage={
                k: v
                for k, v in (r.usage if principal.get("user") == a.id else {}).items()
                if k in {"model", "input", "output", "tokens", "elapsed_ms", "request", "core", "billed"}
            },
        ),
    )


def attach(a, inquiry, pk):
    doc = authorised_doc(a, pk)
    allowed(doc.category == "client" and a.role in FOLLOW)
    relation = Link.objects.filter(document=doc, inquiry=inquiry).first()
    require(not relation or not relation.active, "该原件已经和本票关联。")
    if relation:
        relation.version += 1
        relation.active = True
    else:
        relation = Link(document=doc, inquiry=inquiry)
    relation.save()
    return relation


def reconcile(a, document, parent, reason):
    """Move source references only. Keep both originals, timestamps and prior receipts."""
    doc = authorised_doc(a, document)
    target = authorised_doc(a, parent)
    require(doc != target and doc.category == target.category == "client", "请核实两份原件的可见范围。")
    changes = []
    for row in _arrivals(a).filter(canonical=doc).select_related("document", "owner").order_by("pk"):
        before = _stamp(row)
        row.canonical = target
        row.version += 1
        row.reason = reason
        row.save(update_fields=["canonical", "version", "reason"])
        changes.append(
            Change("arrival", str(row.pk), row.version, before, _stamp(row), target.sha, reason)
        )
    require(changes, "原件已在其他事项处理，请重新核对。")
    return changes


def missing(a):
    return _arrivals(a).filter(document=None).select_related("owner")
