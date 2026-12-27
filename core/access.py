# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from contextlib import contextmanager

from django.core import signing
from django.db import transaction
from django.utils import timezone

from .contracts import Actor, Change, LEAD, FOLLOW, Plan, allowed, found, iso, require
from . import delivery
from .models import Event, Member, Receipt, Team


@contextmanager
def principal(user):
    """Linearize short business calls per small office, never hold the lock for model I/O."""
    allowed(user.is_authenticated)
    with transaction.atomic():
        org = Member.objects.filter(user_id=user.pk).values_list("team_id", flat=True).first()
        allowed(org)
        team = Team.objects.select_for_update().get(pk=org)
        m = Member.objects.filter(user_id=user.pk, team=team, enabled=True, user__is_active=True).first()
        allowed(m)
        yield Actor(org, m.id, m.role, m.name, team.exercise_at or timezone.now(), m.version)


def active(team):
    return Member.objects.filter(team_id=team, enabled=True, user__is_active=True)


def granted(team, app, model, permission):
    """A reissued permission is a new assignment, even with the same codename."""
    from django.contrib.auth import get_user_model
    from django.db.models import OuterRef, Subquery

    grants = get_user_model().user_permissions.through.objects.filter(
        user_id=OuterRef("user_id"),
        permission__content_type__app_label=app,
        permission__content_type__model=model,
        permission__codename=permission,
    )
    return (
        active(team).annotate(grant_id=Subquery(grants.values("pk")[:1])).filter(grant_id__isnull=False)
    )


def colleagues(a):
    return list(active(a.team).order_by("id").values("id", "name", "role"))


def colleague(a, pk, roles=FOLLOW):
    return found(active(a.team).filter(pk=pk, role__in=roles).first())


def suspension(a, member, substitute, reason):
    allowed(a.role == LEAD and a.id != member)
    old = colleague(a, member, FOLLOW | {"buy", "finance", "ops"})
    new = colleague(a, substitute, FOLLOW | {old.role})
    require(old.pk != new.pk, "请指定另一位替补。")
    require(
        new.role in {LEAD, old.role} or (old.role == "sales" and new.role == "duty"),
        "请指定在岗同岗替补或主管，销售也可交给值班。",
    )
    before = {"name": old.name, "enabled": True, "role": old.role}

    def apply():
        old.enabled = False
        old.version += 1
        old.save(update_fields=["enabled", "version"])
        return [
            Change(
                "member",
                str(old.id),
                old.version,
                before,
                {**before, "enabled": False, "substitute": new.name},
                "主管停权",
                reason,
            )
        ]

    return Plan("立即停权及转交", {"from": old.name, "to": new.name, "version": old.version}, apply)


def _signature(a, name, digest, impact):
    return {
        "user": a.id,
        "team": a.team,
        "role": a.role,
        "action": name,
        "authority": a.authority,
        "payload": digest,
        "effects": impact,
    }


def preview(a, action, digest, plan):
    value = _signature(a, action.name, digest, plan.impact)
    return {
        "title": plan.title,
        "impact": plan.impact,
        "rule": action.rule,
        "ticket": signing.dumps(value, salt="gx.preview.v1", compress=True),
    }


def previous(a, key, name, digest):
    old = Receipt.objects.filter(team_id=a.team, actor_id=a.id, key=key).first()
    if old:
        require(old.action == name and old.digest == digest, "该请求号已经用于另一份内容。")
        allowed(old.role == a.role)
        return old.result
    return None


def record(a, name, key, digest, ticket, plan):
    try:
        actual = signing.loads(ticket, salt="gx.preview.v1", max_age=900)
    except signing.BadSignature:
        require(False, "预览无效或已过期，请重新预览。")
    require(actual == _signature(a, name, digest, plan.impact), "预览依据变化，请重新预览。")
    return _persist(a, name, key, digest, plan.apply())


@contextmanager
def receiver(team_code, *, install=False):
    """A separate, non-login principal. Bound to one office, never a staff proxy."""
    from django.contrib.auth import get_user_model

    with transaction.atomic():
        team = Team.objects.select_for_update().get(pk=team_code)
        service = Member.objects.select_related("user").filter(team=team, role="receiver").first()
        if install and service is None:
            user = get_user_model().objects.create_user(f"gx-inbound-{team_code}", is_active=False)
            service = Member.objects.create(team=team, user=user, name="收件服务", role="receiver")
        allowed(service and service.enabled and not service.user.is_active)
        yield Actor(team.pk, service.pk, service.role, service.name, team.exercise_at or timezone.now())


def received(a, action, changes):
    from hashlib import sha256
    from uuid import uuid4

    allowed(a.role == "receiver" and transaction.get_connection().in_atomic_block)
    allowed(action in {"grant", "receive", "read", "inventory", "review"})
    digest = sha256(str([(c.kind, c.object, c.version, c.source) for c in changes]).encode()).hexdigest()
    return _persist(a, "intake." + action, "worker-" + uuid4().hex, digest, changes)


def _persist(a, name, key, digest, changes):
    require(changes, "操作没有产生可核实的结果。")
    entry = changes[0]
    receipt = Receipt(
        team_id=a.team,
        actor_id=a.id,
        key=key,
        role=a.role,
        action=name,
        digest=digest,
        confirmed_at=a.at,
    )
    receipt.result = {
        "receipt": str(receipt.pk),
        "object": entry.object,
        "kind": entry.kind,
        "version": entry.version,
        "action": name,
        "at": iso(a.at),
        "effects": [{"kind": c.kind, "object": c.object, "version": c.version} for c in changes],
    }
    receipt.save()
    for c in changes:
        event = Event.objects.create(
            team_id=a.team,
            actor_id=a.id,
            actor_label=a.name,
            receipt=receipt,
            kind=c.kind,
            object=c.object,
            version=c.version,
            before=c.before,
            after=c.after,
            source=c.source,
            reason=c.reason,
            occurred_at=c.occurred or a.at,
            effective_at=a.at,
        )
        delivery.publish(event)
    return receipt.result


def history(a, kind, object_id):
    events = (
        Event.objects.filter(team_id=a.team, kind=kind, object=object_id)
        .select_related("receipt")
        .order_by("version")
    )
    rows = [
        {
            "id": e.id,
            "kind": kind,
            "object": object_id,
            "version": e.version,
            "action": e.receipt.action,
            "actor": e.actor_label,
            "role": e.receipt.role,
            "source": e.source,
            "reason": e.reason,
            "at": iso(e.effective_at),
            "occurred": iso(e.occurred_at),
            "recorded": iso(e.recorded_at),
            "receipt": str(e.receipt_id),
            "before": e.before,
            "after": e.after,
        }
        for e in events
    ]
    return {"events": found(rows or None)}


def proof(a, kind, obj, version):
    row = found(
        Event.objects.filter(team_id=a.team, kind=kind, object=str(obj), version=version).first()
    )
    return dict(receipt=str(row.receipt_id), actor=row.actor_id, at=row.effective_at)


def offices():
    return Team.objects.order_by("pk").values_list("pk", flat=True)


def last_reviews(a):
    return {
        e.object: e
        for e in Event.objects.filter(team_id=a.team, kind="review")
        .order_by("object", "-version")
        .distinct("object")
    }


def review_notes(a, key):
    """Only the caller's own reminders. Never expose another worker's review payload."""
    entries = Event.objects.filter(
        team_id=a.team, kind="review", object=key, after__owner_id=a.id
    ).order_by("-version")
    return [
        dict(
            at=iso(e.effective_at),
            level=e.after["level"],
            receipt=str(e.receipt_id),
            next_check=e.after["next_check"],
        )
        for e in entries
        if e.after.get("checkpoint")
    ]


def last_handoffs(a, kind, objects):
    """Current owner only, one narrow projection, no reasons or documents on the queue."""
    changes = (
        Event.objects.filter(team_id=a.team, kind=kind, object__in=objects)
        .order_by("object", "-version")
        .distinct("object")
        .values_list("object", "version", "receipt__action", "before__owner_id", "before__pending")
    )
    return {
        obj: (version, action, pending)
        for obj, version, action, owner, pending in changes
        if owner == a.id and pending
    }


def completion_order(a, kind, objects):
    """Committed event order within a locked office also covers equal effective timestamps."""
    return dict(
        Event.objects.filter(team_id=a.team, kind=kind, object__in=[str(i) for i in objects])
        .order_by("id")
        .values_list("object", "id")
    )
