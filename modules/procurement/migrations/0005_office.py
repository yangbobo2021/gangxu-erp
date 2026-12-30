# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>

import django.db.models.deletion
import uuid
from django.db import migrations, models


def protect(apps, schema_editor):
    from django.db.migrations.exceptions import IrreversibleError

    with schema_editor.connection.cursor() as cur:
        for table in ("procurement_cover", "procurement_officeterms", "procurement_method"):
            cur.execute("LOCK TABLE " + table + " IN ACCESS EXCLUSIVE MODE")
            cur.execute("SELECT 1 FROM " + table + " LIMIT 1")
            if cur.fetchone():
                raise IrreversibleError("已存在办理记录或公司约定，请保留并从整库备份演练恢复。")


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0007_typed_work"),
        ("procurement", "0004_draft_review"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="ratehelp",
            options={
                "permissions": [
                    ("self_buy", "本人核价与自办选用"),
                    ("price_for", "接受定价委托"),
                    ("ask_for", "限时代理提请核价"),
                ]
            },
        ),
        migrations.CreateModel(
            name="Cover",
            fields=[
                (
                    "job",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.PROTECT,
                        primary_key=True,
                        serialize=False,
                        to="core.job",
                    ),
                ),
                ("inquiry", models.UUIDField(db_index=True)),
                ("scope", models.JSONField()),
                (
                    "buyer",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="core.member",
                    ),
                ),
                (
                    "principal",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="core.member",
                    ),
                ),
                (
                    "worker",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="core.member",
                    ),
                ),
            ],
        ),
        migrations.CreateModel(
            name="OfficeTerms",
            fields=[
                (
                    "team",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.PROTECT,
                        primary_key=True,
                        serialize=False,
                        to="core.team",
                    ),
                ),
                ("self_buy", models.BooleanField(default=False)),
                ("full_price", models.BooleanField(default=False)),
                (
                    "threshold",
                    models.DecimalField(decimal_places=2, max_digits=12, null=True),
                ),
                (
                    "supervisor",
                    models.ForeignKey(
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        to="core.member",
                    ),
                ),
            ],
        ),
        migrations.CreateModel(
            name="Method",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("customer", models.CharField(max_length=48)),
                (
                    "maximum",
                    models.DecimalField(decimal_places=3, max_digits=12, null=True),
                ),
                ("enabled", models.BooleanField(default=True)),
                ("version", models.PositiveIntegerField(default=1)),
                ("meaning", models.CharField(max_length=48)),
                (
                    "actor",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="core.member",
                    ),
                ),
                (
                    "person",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="core.member",
                    ),
                ),
                (
                    "source",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        to="procurement.ratehelp",
                    ),
                ),
                (
                    "team",
                    models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="core.team"),
                ),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(
                        fields=("team", "actor", "customer"),
                        name="personal_rate_method",
                    )
                ],
            },
        ),
        migrations.RunPython(migrations.RunPython.noop, protect),
    ]
