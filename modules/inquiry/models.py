# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
import uuid

from django.db import models
from django.db.models import F, Q


class Inquiry(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    team = models.ForeignKey("core.Team", on_delete=models.PROTECT)
    version = models.PositiveIntegerField(default=1)
    basis = models.PositiveIntegerField(default=1)
    reference = models.CharField("客户参考", max_length=48)
    customer_code = models.CharField("客户编号", max_length=48)
    customer = models.CharField("客户名称", max_length=240)
    contact = models.CharField("联系人", max_length=240)
    received_at = models.DateTimeField("原始收件时刻")
    registered_at = models.DateTimeField("登记时刻")
    due_at = models.DateTimeField("首次实质回复期限")
    owner = models.ForeignKey("core.Member", on_delete=models.PROTECT, related_name="+")
    pending = models.ForeignKey("core.Member", on_delete=models.PROTECT, related_name="+", null=True)
    cargo = models.CharField("品名", max_length=240)
    boxes = models.PositiveIntegerField("件数")
    gross_kg = models.DecimalField("毛重", max_digits=12, decimal_places=3)
    volume_cbm = models.DecimalField("体积", max_digits=12, decimal_places=4)
    ready_at = models.DateTimeField("货好时间")
    route = models.CharField("航线", max_length=24)
    service = models.CharField("服务范围", max_length=60)
    preference = models.CharField("客户要求原话", max_length=240)
    source = models.CharField("原件引用", max_length=240)

    holds = models.JSONField(default=list)
    checks = models.JSONField(default=dict)
    replied_at = models.DateTimeField(null=True)
    reply_link = models.UUIDField(null=True)
    promise_due = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["team", "customer_code", "reference"], name="unique_customer_request"
            ),
            models.CheckConstraint(
                condition=Q(boxes__gt=0, gross_kg__gt=0, volume_cbm__gt=0),
                name="physical_quantity_positive",
            ),
            models.CheckConstraint(condition=~Q(pending=F("owner")), name="distinct_pending_owner"),
        ]
        indexes = [models.Index(fields=["team", "due_at"])]


class Demand(models.Model):
    """A bounded customer need. Each document has its own status within this scope."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    job = models.OneToOneField("core.Job", on_delete=models.PROTECT)
    customer_code = models.CharField(max_length=48, blank=True)
    reference = models.CharField(max_length=48, blank=True)
    inquiry = models.ForeignKey(Inquiry, null=True, on_delete=models.PROTECT)
    materials = models.JSONField(default=list)
    decisions = models.JSONField(default=dict)

    class Meta:
        indexes = [models.Index(fields=["customer_code", "reference"])]
