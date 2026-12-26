# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Disposable fictional office. Clock control belongs to the test harness only."""

import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from django.contrib.auth import get_user_model
from django.db import transaction

from core.contracts import SHANGHAI
from core.models import Member, Team
from core.mandates import terms
from modules.procurement.models import Supplier
from modules.parties.models import Account, Agreement, Contact
from runtime.operations import execute
from core.access import principal

FIXTURES = Path(__file__).resolve().parents[1] / "acceptance" / "fixtures"
ROSTER = {
    "su": ("苏禾", "duty"),
    "lin": ("林悦", "sales"),
    "zhou": ("周明", "buy"),
    "tang": ("唐宁", "ops"),
    "xu": ("许晴", "finance"),
    "chen": ("陈岚", "lead"),
    "b": ("陆羽", "duty"),
}


def clock(value, day=14, *, advance=False):
    dt = datetime.fromisoformat(f"2026-12-{day:02d}T{value}").replace(tzinfo=SHANGHAI)
    if advance:
        team = Team.objects.get(pk="SHA-A")
        if dt < team.exercise_at:
            raise ValueError("不能倒拨当前演练时钟")
        team.exercise_at = dt
        team.save(update_fields=["exercise_at"])
    return dt


def intake():
    return {
        "customer_code": "A-017",
        "customer": "岚川纸品",
        "contact": "何澄",
        "reference": "LC-184",
        "cargo": "纸质笔记本",
        "boxes": 15,
        "volume_cbm": "1.30",
        "gross_kg": "120",
        "received_at": clock("09:00").isoformat(),
        "due_at": clock("11:00").isoformat(),
        "ready_at": clock("09:00", 17).isoformat(),
        "source": "01-LC184.eml",
        "route": "PVG-FRA",
        "preference": "优先直达",
        "service": "机场到机场",
        "to": Member.objects.get(user__username="lin").pk,
    }


def act(member, name, data, key=None):
    with principal(member.user) as actor:
        ticket = execute(actor, name, "preview", {"data": data})["ticket"]
        return execute(
            actor, name, "commit", {"data": data, "ticket": ticket, "key": key or secrets.token_hex(16)}
        )


def _practice_users(passwords):
    """Prepare distinct disposable logins. Only the caller writes to the database."""
    if not passwords:
        return {}
    User = get_user_model()

    def prepare(login):
        user = User(username=login)
        user.set_password(passwords.get(login))
        return user

    with ThreadPoolExecutor(max_workers=4) as pool:
        return {user.username: user for user in pool.map(prepare, ROSTER)}


@transaction.atomic
def seed(passwords=None):
    for code in ("SHA-A", "SHA-B"):
        Team.objects.create(
            code=code, name="澄原货运上海组" if code == "SHA-A" else "旁观组", exercise_at=clock("10:30")
        )
    people = {}
    prepared = _practice_users(passwords)
    for login, (name, role) in ROSTER.items():
        team = "SHA-A" if login != "b" else "SHA-B"
        if prepared:
            user = prepared[login]
            user.save(force_insert=True)
        else:
            user = get_user_model().objects.create_user(login)
        people[login] = Member.objects.create(team_id=team, user=user, name=name, role=role)
    if passwords is None:
        # Non-login test office only. An interactive office always starts without a grant.
        person = people["su"]
        person.read_mandate = terms(person, clock("18:00")) | {"since": clock("08:00").isoformat()}
        person.save(update_fields=["read_mandate"])
    act(
        people["b"],
        "inquiry.register",
        intake()
        | {
            "customer_code": "B-017",
            "gross_kg": "77",
            "to": None,
            "source": "B-登记原件",
            "contact": "陆大为",
        },
    )
    for org, code, name, address in (
        ("SHA-A", "A-017", "何澄", "he.cheng@lc-paper.example"),
        ("SHA-B", "B-017", "陆大为", "lu@another.example"),
    ):
        customer = Account.objects.create(team_id=org, code=code, name="岚川纸品")
        Contact.objects.create(account=customer, name=name, address=address, roles=["inquire", "amend"])
        Agreement.objects.create(
            account=customer,
            payer=customer,
            version=1,
            start=clock("00:00", 1),
            until=clock("00:00", 31),
            basis="本客户付费，付款条件待核",
        )
    for code, name in [("A", "Alpine"), ("B", "Birch"), ("C", "Cedar")]:
        Supplier.objects.create(
            team_id="SHA-A", code=code, name=name, address=f"rates@{name.lower()}-rate.example"
        )
    return people


def attach(member, uid, number):
    return act(
        member,
        "mail.link",
        {
            "inquiry": str(uid),
            "filename": next(FIXTURES.glob(f"{number:02d}-*.eml")).name,
            "reason": "核对来源并归入这份询价",
        },
    )
