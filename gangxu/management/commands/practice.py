# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
import secrets

from django.core.management.base import BaseCommand

from dev.scenario import ROSTER, seed
from dev.journey import CHECKPOINTS, checkpoint


class Command(BaseCommand):
    help = "仅在新演练库装入虚构人员，每次独立生成口令。"

    def add_arguments(self, parser):
        parser.add_argument("scenario", choices=CHECKPOINTS)

    def handle(self, scenario, **options):
        passwords = {name: secrets.token_urlsafe(8) for name in ROSTER}
        people = seed(passwords)
        checkpoint(people, scenario)
        self.stdout.write("仅本次隔离演练有效，请勿共享口令或上传日志。")
        for login, (name, role) in ROSTER.items():
            self.stdout.write(f"{name}  {login:<7} {passwords[login]}")
