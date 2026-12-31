# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Shared enterprise identity, execution and history. Each change points to one receipt."""

import uuid

from django.conf import settings
from django.db import models


class Team(models.Model):
    code = models.CharField(max_length=24, primary_key=True)
    name = models.CharField(max_length=100)
    # Only a training deployment can supply an effective time. Wall time stays on receipts.
    exercise_at = models.DateTimeField(null=True)


class Member(models.Model):
    team = models.ForeignKey(Team, on_delete=models.PROTECT)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    name = models.CharField(max_length=60)
    role = models.CharField(max_length=24)
    enabled = models.BooleanField(default=True)
    # One expressly limited purpose. Older members have no inferred authority.
    read_mandate = models.JSONField(default=dict)
    prepare_mandate = models.JSONField(default=dict)
    version = models.PositiveIntegerField(default=1)


class Receipt(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    team = models.ForeignKey(Team, on_delete=models.PROTECT)
    actor = models.ForeignKey(Member, on_delete=models.PROTECT)
    role = models.CharField(max_length=24)
    key = models.CharField(max_length=100)
    action = models.CharField(max_length=96)
    digest = models.CharField(max_length=64)
    result = models.JSONField()
    confirmed_at = models.DateTimeField()
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["team", "actor", "key"], name="one_actor_request"),
        ]


class Event(models.Model):
    team = models.ForeignKey(Team, on_delete=models.PROTECT)
    actor = models.ForeignKey(Member, on_delete=models.PROTECT)
    actor_label = models.CharField(max_length=60)
    receipt = models.ForeignKey(Receipt, on_delete=models.PROTECT)
    kind = models.CharField(max_length=48)
    object = models.CharField(max_length=96)
    version = models.PositiveIntegerField()
    before = models.JSONField()
    after = models.JSONField()
    source = models.TextField()
    reason = models.TextField()
    occurred_at = models.DateTimeField()
    effective_at = models.DateTimeField()
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["team", "kind", "object", "version"], name="one_object_version"
            ),
        ]


class Run(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    team = models.ForeignKey(Team, on_delete=models.PROTECT)
    actor = models.ForeignKey(Member, on_delete=models.PROTECT)
    role = models.CharField(max_length=24)
    intent = models.CharField(max_length=32)
    inquiry = models.UUIDField(null=True)
    aliases = models.JSONField(default=list)
    proposal = models.JSONField(default=dict)
    key = models.CharField(max_length=100)
    request_hash = models.CharField(max_length=64)
    request = models.JSONField()
    scope = models.JSONField()
    state = models.CharField(max_length=24, default="queued")
    detail = models.CharField(max_length=300, default="已收到任务，等待处理。")
    result = models.JSONField(default=dict)
    landing = models.JSONField(null=True)
    created = models.DateTimeField(auto_now_add=True)
    started = models.DateTimeField(null=True)
    finished = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["team", "actor", "key"], name="one_task_request"),
            models.CheckConstraint(
                condition=(
                    models.Q(intent="work", inquiry__isnull=True, scope__has_key="targets")
                    | models.Q(intent__in=["plan", "extract"], inquiry__isnull=False)
                    | models.Q(intent="prepare", inquiry__isnull=False, scope__has_key="round")
                ),
                name="typed_work_target",
            ),
        ]
        indexes = [models.Index(fields=["state", "created"])]


class Invocation(models.Model):
    run = models.OneToOneField(Run, on_delete=models.PROTECT)
    usage = models.JSONField()


class Dispatch(models.Model):
    event = models.OneToOneField(Event, on_delete=models.PROTECT)
    delivered_at = models.DateTimeField(null=True, db_index=True)


class Followup(models.Model):
    """A rebuildable projection for reminders, never the authority for permissions or ownership."""

    team = models.ForeignKey(Team, on_delete=models.PROTECT)
    inquiry = models.UUIDField()
    reference = models.CharField(max_length=48)
    version = models.PositiveIntegerField()
    owner = models.ForeignKey(Member, on_delete=models.PROTECT)
    due_at = models.DateTimeField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["team", "inquiry"], name="one_due_item")]


class Workspace(models.Model):
    """Private UI continuation, never an authorization to change business state."""

    team = models.ForeignKey(Team, on_delete=models.PROTECT)
    actor = models.ForeignKey(Member, on_delete=models.PROTECT)
    role = models.CharField(max_length=24)
    inquiry = models.UUIDField()
    revision = models.PositiveIntegerField(default=0)
    basis = models.CharField(max_length=64)
    view = models.JSONField()
    touched = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["actor", "role", "team", "inquiry"], name="private_desk")
        ]


class Job(models.Model):
    """A company obligation, independent of an employee session or a model attempt."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    team = models.ForeignKey(Team, on_delete=models.PROTECT)
    version = models.PositiveIntegerField(default=1)
    purpose = models.CharField(max_length=40)
    owner = models.ForeignKey(Member, on_delete=models.PROTECT, related_name="+")
    pending = models.ForeignKey(Member, on_delete=models.PROTECT, related_name="+", null=True)
    opened_at = models.DateTimeField()
    due_at = models.DateTimeField()
    next_check = models.DateTimeField()
    state = models.CharField(max_length=24, default="open")
    outcome = models.CharField(max_length=120, blank=True)

    class Meta:
        indexes = [models.Index(fields=["team", "owner", "state", "next_check"])]
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(pending=models.F("owner")), name="job_distinct_assignee"
            )
        ]
