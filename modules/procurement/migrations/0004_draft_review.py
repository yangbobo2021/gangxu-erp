# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
import django.db.models.deletion
from django.db import migrations, models
from django.db.migrations.exceptions import IrreversibleError


def guard_rollback(apps, schema_editor):
    # In the same migration transaction as DROP. A writer cannot race this check.
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("LOCK TABLE procurement_draftreview IN ACCESS EXCLUSIVE MODE")
        cursor.execute("SELECT 1 FROM procurement_draftreview LIMIT 1")
        if cursor.fetchone():
            raise IrreversibleError("已有指定稿送选，请保留当前表与回执，使用完整备份恢复。")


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
        migrations.RunPython(migrations.RunPython.noop, guard_rollback),
    ]
