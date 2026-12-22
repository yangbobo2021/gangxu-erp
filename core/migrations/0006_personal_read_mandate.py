# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0005_inbound"),
    ]

    operations = [
        migrations.AddField(
            model_name="member",
            name="read_mandate",
            field=models.JSONField(default=dict),
        ),
    ]
