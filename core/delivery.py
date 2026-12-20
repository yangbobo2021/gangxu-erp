# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Local durable event delivery. No external effect. A failed transaction leaves the event pending."""

from django.db import transaction
from django.utils import timezone

from .models import Dispatch, Followup


def publish(event):
    if event.kind == "inquiry":
        Dispatch.objects.create(event=event)


def apply(event):
    row = event.after
    change = {
        "owner_id": row["owner_id"],
        "due_at": row["promise_due"] or row["due_at"],
        "reference": row["reference"],
        "version": event.version,
    }
    followup, made = Followup.objects.select_for_update().get_or_create(
        team_id=event.team_id, inquiry=event.object, defaults=change
    )
    if not made and followup.version < event.version:
        Followup.objects.filter(pk=followup.pk, version__lt=event.version).update(**change)


@transaction.atomic
def one():
    item = (
        Dispatch.objects.select_for_update(skip_locked=True)
        .filter(delivered_at=None)
        .order_by("pk")
        .first()
    )
    if item is None:
        return False
    apply(item.event)
    item.delivered_at = timezone.now()
    item.save(update_fields=["delivered_at"])
    return True
