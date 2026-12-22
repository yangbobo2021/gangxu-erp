# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Worker for local-only operation. Only an explicit acceptance harness injects a live provider."""

import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from core.agent import Offline
from core import delivery, access
from runtime import tracking
from runtime.assistance import work_once


class Command(BaseCommand):
    help = "领取本地任务。默认关闭外部模型，不产生付费请求。"

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")

    def handle(self, once, **options):
        next_check = 0
        while True:
            close_old_connections()
            if time.monotonic() >= next_check:
                for team in access.offices():
                    tracking.tick(team)
                next_check = time.monotonic() + 5
            processed = work_once(Offline())
            processed = delivery.one() or processed
            if once:
                return
            if not processed:
                time.sleep(0.7)
