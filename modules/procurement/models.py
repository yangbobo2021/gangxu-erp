# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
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
