# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0006_personal_read_mandate"),
        ("procurement", "0002_ratecheck_selection"),
    ]

    operations = [
        migrations.CreateModel(
            name="RateHelp",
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
                ("basis", models.PositiveIntegerField()),
                ("scope", models.JSONField()),
                ("checks", models.JSONField(default=list)),
                (
                    "requester",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT, to="core.member"
                    ),
                ),
            ],
        ),
    ]
