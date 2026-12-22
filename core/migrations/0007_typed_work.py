# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0006_personal_read_mandate"),
    ]

    operations = [
        migrations.AddField(
            model_name="run",
            name="aliases",
            field=models.JSONField(default=list),
        ),
        migrations.AddField(
            model_name="run",
            name="proposal",
            field=models.JSONField(default=dict),
        ),
        migrations.AlterField(
            model_name="run",
            name="inquiry",
            field=models.UUIDField(null=True),
        ),
        migrations.AddConstraint(
            model_name="run",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("inquiry__isnull", True),
                        ("intent", "work"),
                        ("scope__has_key", "targets"),
                    ),
                    models.Q(
                        ("inquiry__isnull", False), ("intent__in", ["plan", "extract"])
                    ),
                    _connector="OR",
                ),
                name="typed_work_target",
            ),
        ),
    ]
