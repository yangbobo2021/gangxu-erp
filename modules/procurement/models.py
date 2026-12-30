# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
import uuid
from django.db import models


class Supplier(models.Model):
    team = models.ForeignKey("core.Team", on_delete=models.PROTECT)
    code = models.CharField(max_length=16)
    name = models.CharField(max_length=120)
    address = models.EmailField()
    customer = models.CharField(max_length=48, blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["team", "code"], name="unique_supplier_in_office"),
            models.UniqueConstraint(fields=["team", "address"], name="unique_rate_source"),
        ]


class Record(models.Model):
    team = models.ForeignKey("core.Team", on_delete=models.PROTECT)
    inquiry = models.UUIDField()
    link = models.UUIDField()
    version = models.PositiveIntegerField(default=1)
    binding = models.CharField(max_length=64)
    facts = models.JSONField()

    class Meta:
        abstract = True


class RateCheck(Record):
    class Meta:
        constraints = [models.UniqueConstraint(fields=["team", "link"], name="one_rate_check")]


class Selection(Record):
    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["team", "inquiry"], name="one_internal_selection")
        ]


class RateHelp(models.Model):
    """Only the independent delivery of a rate check. Never ownership of the customer."""

    job = models.OneToOneField("core.Job", primary_key=True, on_delete=models.PROTECT)
    inquiry = models.UUIDField(db_index=True)
    basis = models.PositiveIntegerField()
    requester = models.ForeignKey("core.Member", on_delete=models.PROTECT)
    scope = models.JSONField()
    checks = models.JSONField(default=list)

    class Meta:
        permissions = [
            ("self_buy", "本人核价与自办选用"),
            ("price_for", "接受定价委托"),
            ("ask_for", "限时代理提请核价"),
        ]


class DraftReview(models.Model):
    """A single internal decision. Its Job carries the live responsibility and timer."""

    job = models.OneToOneField("core.Job", on_delete=models.PROTECT)
    inquiry = models.UUIDField(db_index=True)
    requester = models.ForeignKey("core.Member", on_delete=models.PROTECT, related_name="+")
    reviewer = models.ForeignKey("core.Member", on_delete=models.PROTECT, related_name="+")
    scope = models.JSONField()

    class Meta:
        permissions = [("decide_draft", "独立确认指定内部稿")]


class OfficeTerms(models.Model):
    """Provisioned terms. No row means the standard split duties."""

    team = models.OneToOneField("core.Team", primary_key=True, on_delete=models.PROTECT)
    self_buy = models.BooleanField(default=False)
    full_price = models.BooleanField(default=False)
    threshold = models.DecimalField(max_digits=12, decimal_places=2, null=True)
    supervisor = models.ForeignKey("core.Member", on_delete=models.PROTECT, null=True)


class Method(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    team = models.ForeignKey("core.Team", on_delete=models.PROTECT)
    actor = models.ForeignKey("core.Member", on_delete=models.PROTECT, related_name="+")
    customer = models.CharField(max_length=48)
    source = models.ForeignKey(RateHelp, on_delete=models.PROTECT)
    person = models.ForeignKey("core.Member", on_delete=models.PROTECT, related_name="+")
    maximum = models.DecimalField(max_digits=12, decimal_places=3, null=True)
    enabled = models.BooleanField(default=True)
    version = models.PositiveIntegerField(default=1)
    meaning = models.CharField(max_length=48)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["team", "actor", "customer"], name="personal_rate_method")
        ]


class Cover(models.Model):
    """Only entrust one request to one named buyer, never transfer customer or sales access."""

    job = models.OneToOneField("core.Job", primary_key=True, on_delete=models.PROTECT)
    inquiry = models.UUIDField(db_index=True)
    principal = models.ForeignKey("core.Member", on_delete=models.PROTECT, related_name="+")
    worker = models.ForeignKey("core.Member", on_delete=models.PROTECT, related_name="+")
    buyer = models.ForeignKey("core.Member", on_delete=models.PROTECT, related_name="+")
    scope = models.JSONField()
