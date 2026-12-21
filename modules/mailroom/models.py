# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
import uuid

from django.db import models


class Document(models.Model):
    """One immutable set of received bytes per tenant."""

    id = models.UUIDField(default=uuid.uuid4, primary_key=True)
    team = models.ForeignKey("core.Team", on_delete=models.PROTECT)
    sha = models.CharField(max_length=64)
    filename = models.CharField(max_length=160)
    mime_id = models.CharField(max_length=255)
    root = models.CharField(max_length=255)
    category = models.CharField(max_length=24)
    sender = models.CharField(max_length=255)
    subject = models.CharField(max_length=320)
    received_at = models.DateTimeField()
    recorded_at = models.DateTimeField(auto_now_add=True)
    raw = models.BinaryField()
    body = models.TextField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["team", "sha"], name="unique_org_file")]


class Part(models.Model):
    document = models.ForeignKey(Document, on_delete=models.PROTECT, related_name="parts")
    position = models.PositiveSmallIntegerField()
    filename = models.CharField(max_length=160)
    sha = models.CharField(max_length=64)
    mime = models.CharField(max_length=100)
    raw = models.BinaryField()
    text = models.TextField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["document", "position"], name="one_part_position")
        ]


class Link(models.Model):
    id = models.UUIDField(default=uuid.uuid4, primary_key=True)
    inquiry = models.UUIDField(db_index=True)
    document = models.ForeignKey(Document, on_delete=models.PROTECT)
    version = models.PositiveIntegerField(default=1)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["document", "inquiry"], name="unique_org_link")]


class Mailbox(models.Model):
    """One authorized read-only folder per office. Secrets stay in the transport."""

    team = models.OneToOneField("core.Team", primary_key=True, on_delete=models.PROTECT)
    version = models.PositiveIntegerField(default=1)
    duty = models.ForeignKey("core.Member", on_delete=models.PROTECT, related_name="+")
    enabled = models.BooleanField(default=False)
    model = models.BooleanField(default=False)
    folder = models.CharField(max_length=96, default="INBOX")
    epoch = models.CharField(max_length=40, blank=True)
    inventory = models.JSONField(default=list)
    observed_at = models.DateTimeField(null=True)
    complete_at = models.DateTimeField(null=True)
    problem = models.CharField(max_length=240, blank=True)


class Arrival(models.Model):
    """A delivery or a known hole. A manual copy never advances an IMAP cursor."""

    id = models.UUIDField(default=uuid.uuid4, primary_key=True)
    team = models.ForeignKey("core.Team", on_delete=models.PROTECT)
    version = models.PositiveIntegerField(default=1)
    channel = models.CharField(max_length=16)
    epoch = models.CharField(max_length=40)
    uid = models.CharField(max_length=100)
    owner = models.ForeignKey("core.Member", on_delete=models.PROTECT)
    expected_at = models.DateTimeField()
    observed_at = models.DateTimeField()
    received_at = models.DateTimeField(null=True)
    acquired_at = models.DateTimeField(null=True)
    document = models.ForeignKey(Document, on_delete=models.PROTECT, null=True)
    canonical = models.ForeignKey(Document, on_delete=models.PROTECT, null=True, related_name="arrivals")
    reason = models.CharField(max_length=240, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["team", "channel", "epoch", "uid"], name="one_delivery")
        ]


class Reading(models.Model):
    """One attempt per new content. Processing status and invocation are not business facts."""

    document = models.OneToOneField(Document, primary_key=True, on_delete=models.PROTECT)
    version = models.PositiveIntegerField(default=1)
    grant = models.PositiveIntegerField()
    state = models.CharField(max_length=24)
    detail = models.CharField(max_length=240)
    locations = models.JSONField(default=list)
    limits = models.JSONField(default=list)
    scope = models.JSONField(default=dict)
    started = models.DateTimeField(null=True)
    finished = models.DateTimeField(null=True)
    result = models.JSONField(default=dict)
    usage = models.JSONField(default=dict)
