# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0007_typed_work"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="run",
            name="typed_work_target",
        ),
        migrations.AddField(
            model_name="member",
            name="prepare_mandate",
            field=models.JSONField(default=dict),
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
                    models.Q(("inquiry__isnull", False), ("intent__in", ["plan", "extract"])),
                    models.Q(
                        ("inquiry__isnull", False),
                        ("intent", "prepare"),
                        ("scope__has_key", "round"),
                    ),
                    _connector="OR",
                ),
                name="typed_work_target",
            ),
        ),
        migrations.RunPython(migrations.RunPython.noop),
    ]
