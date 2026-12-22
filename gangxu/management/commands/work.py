# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Worker for local-only operation. Only an explicit acceptance harness injects a live provider."""

import os
import time

from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections

from core.agent import Offline
from core import delivery, access
from runtime import tracking
from runtime.assistance import work_once


class Command(BaseCommand):
    help = "领取本地任务。默认关闭外部模型，不产生付费请求。"

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")
        group = parser.add_mutually_exclusive_group()
        group.add_argument("--monitor-only", action="store_true")
        group.add_argument("--model-team", help="仅受控虚构演练库，须另配 GX_WORK_MODEL。")

    def handle(self, once, monitor_only, model_team, **options):
        engine, provider = Offline(), None
        if model_team:
            from infrastructure.personal import PersonalTransport
            from assistant.deep import Deep

            try:
                provider = PersonalTransport(os.environ["GX_WORK_MODEL"], model_team)
                engine = Deep(provider)
            except Exception:
                raise CommandError("请核实虚构机构、个人模型许可与调用额度。") from None
        next_check = 0
        while True:
            close_old_connections()
            if not model_team and time.monotonic() >= next_check:
                for team in access.offices():
                    tracking.tick(team)
                next_check = time.monotonic() + 5
            processed = False if monitor_only else work_once(engine, provider)
            if not model_team:
                processed = delivery.one() or processed
            if once:
                return
            if not processed:
                time.sleep(0.7)
