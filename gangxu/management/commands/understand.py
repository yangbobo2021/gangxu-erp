# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""A dedicated worker. No browser, no human login, no authority to execute an action."""

import os
import time

from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections

from assistant.deep import Deep
from infrastructure.mail_agent import IntakeTransport
from runtime import reading


class Command(BaseCommand):
    help = "仅为经指纹授权的虚构原件调用标准模型。独立于收信和手工作业。"

    def add_arguments(self, parser):
        parser.add_argument("--team", required=True)
        parser.add_argument("--once", action="store_true")

    def handle(self, team, once, **options):
        try:
            provider = IntakeTransport(os.environ["GX_INTAKE_MODEL"], team)
        except Exception:
            raise CommandError("请核对本次虚构材料的标准模型配置和用量记录。") from None
        engine = Deep(provider)
        while True:
            close_old_connections()
            processed = reading.step(team, engine, provider)
            if once:
                return
            if not processed:
                time.sleep(1)
