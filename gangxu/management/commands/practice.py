# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
import secrets

from django.core.management.base import BaseCommand

from dev.scenario import ROSTER, seed, attach, clock
from dev.journey import opening, offered, drafted, make_drafts, review


class Command(BaseCommand):
    help = "仅在新演练库装入虚构人员，每次独立生成口令。"

    def add_arguments(self, parser):
        parser.add_argument(
            "scenario", choices=["empty", "inquiry", "rates", "drafts", "changed", "revised"]
        )

    def handle(self, scenario, **options):
        passwords = {name: secrets.token_urlsafe(8) for name in ROSTER}
        people = seed(passwords)
        if scenario == "inquiry":
            opening(people)
        if scenario == "rates":
            offered(people)
        if scenario in ["drafts", "changed", "revised"]:
            uid, _ = drafted(people)
            if scenario != "drafts":
                clock("11:30", advance=True)
                link = attach(people["lin"], uid, 10)["object"]
                if scenario == "revised":
                    clock("11:40", advance=True)
                    review(people["lin"], uid, link, ["gross_kg"], {"gross_kg": "245"})
                    make_drafts(people, uid)
        self.stdout.write("仅本次隔离演练有效，请勿共享口令或上传日志。")
        for login, (name, role) in ROSTER.items():
            self.stdout.write(f"{name}  {login:<7} {passwords[login]}")
