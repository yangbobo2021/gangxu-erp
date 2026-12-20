# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
import uuid
from django.db import models


class Draft(models.Model):
    id = models.UUIDField(default=uuid.uuid4, primary_key=True)
    team = models.ForeignKey("core.Team", on_delete=models.PROTECT)
    inquiry = models.UUIDField()
    link = models.UUIDField()
    sequence = models.PositiveIntegerField()
    version = models.PositiveIntegerField(default=1)
    snapshot = models.JSONField()
    picked_at = models.DateTimeField(null=True)
    picked_by = models.ForeignKey("core.Member", null=True, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["team", "inquiry", "link", "sequence"], name="one_draft_revision"
            )
        ]
