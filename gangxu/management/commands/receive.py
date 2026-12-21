# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Explicitly provision or poll a synthetic read-only inbox. No outbound transport."""

import json
import os
import time

from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections

from core import access
from infrastructure import imap
from runtime import intake


def poll(team, config):
    grant = intake.authorized(team)
    if not grant:
        return intake.lost(team, grant)
    try:
        with imap.connect(config) as folder:
            return intake.collect(team, folder, grant)
    except PermissionError:
        return intake.lost(team, grant, denied=True)
    except (OSError, ValueError):
        return intake.lost(team, grant)


class Command(BaseCommand):
    help = "仅限隔离测试邮箱。显式授权、停用或持续清点，绝不外发。"

    def add_arguments(self, parser):
        parser.add_argument(
            "mode", choices=["enable", "pause", "once", "poll", "status", "model-off", "model-on"]
        )
        parser.add_argument("--team", required=True)

    def handle(self, mode, team, **options):
        if mode == "status":
            with access.receiver(team) as a:
                self.stdout.write(json.dumps(intake.mailbox.coverage(a), ensure_ascii=False))
            return
        if mode in {"pause", "model-off", "model-on"}:
            with access.receiver(team) as a:
                b = intake.mailbox.box(a)
                enabled = False if mode == "pause" else b.enabled
                model = b.model if mode == "pause" else mode == "model-on"
                changes = intake.mailbox.grant(a, enabled, model, f"管理员指令 {mode}")
                self.stdout.write(json.dumps(access.received(a, "grant", changes)))
            return
        try:
            config = imap.configuration(os.environ["GX_INBOX"])
        except (ValueError, KeyError, OSError):
            raise CommandError("缺少有效的隔离收件配置。") from None
        if team != config.get("team"):
            raise CommandError("未授权的团队。")
        if mode == "enable":
            self.stdout.write(json.dumps(intake.configure(team, enabled=True, model=False)))
            return
        last = None
        while True:
            close_old_connections()
            result = poll(team, config)
            key = (
                result["version"],
                result["received"],
                result["total"],
                result["problem"],
                result["gaps"],
            )
            if last != key:
                self.stdout.write(json.dumps(result, ensure_ascii=False))
                self.stdout.flush()
                last = key
            if mode == "once":
                return
            time.sleep(5)
