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
