# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0007_typed_work"),
        ("procurement", "0003_rate_help"),
    ]

    operations = [
        migrations.CreateModel(
            name="DraftReview",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("inquiry", models.UUIDField(db_index=True)),
                ("scope", models.JSONField()),
                (
                    "job",
                    models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, to="core.job"),
                ),
                (
                    "requester",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT, related_name="+", to="core.member"
                    ),
                ),
                (
                    "reviewer",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT, related_name="+", to="core.member"
                    ),
                ),
            ],
            options={
                "permissions": [("decide_draft", "独立确认指定内部稿")],
            },
        ),
    ]
