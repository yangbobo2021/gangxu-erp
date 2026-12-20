# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from django.db import models


class Account(models.Model):
    team = models.ForeignKey("core.Team", on_delete=models.PROTECT)
    code = models.CharField(max_length=48)
    name = models.CharField(max_length=240)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["team", "code"], name="one_org_account")]


class Contact(models.Model):
    account = models.ForeignKey(Account, on_delete=models.PROTECT)
    name = models.CharField(max_length=240)
    address = models.EmailField()
    enabled = models.BooleanField(default=True)
    roles = models.JSONField(default=list)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["account", "address"], name="unique_account_email")
        ]


class Agreement(models.Model):
    account = models.ForeignKey(Account, on_delete=models.PROTECT)
    payer = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="+")
    scope = models.CharField(max_length=48, blank=True)
    version = models.PositiveIntegerField()
    start = models.DateTimeField()
    until = models.DateTimeField()
    basis = models.CharField(max_length=160)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["account", "version"], name="one_agreement_version")
        ]


class Verification(models.Model):
    team = models.ForeignKey("core.Team", on_delete=models.PROTECT)
    inquiry = models.UUIDField()
    version = models.PositiveIntegerField(default=1)
    proof = models.JSONField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["team", "inquiry"], name="one_current_identity")]
