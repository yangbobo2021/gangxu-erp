# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Exercise the real transport policy without calling a model or reading a key."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from django.test import TestCase

from core.agent import Unavailable
from core.contracts import Problem
from core.models import Run, Invocation
from dev.scenario import act
from infrastructure.personal import PersonalTransport
from infrastructure.standard import fingerprint
from modules.mailroom.models import Reading
from runtime import assistance, reading, intake
from .test_adopt import pair, rows, setup
from .test_mr_runs import api, command
from .test_reading import Reader


class Charging(TestCase):
    def setUp(self):
        self.p = setup()
        self.su = self.p["su"]
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.ledger = root / "batch"
        self.ledger.write_text('{"authorized":"synthetic-only","max_calls":10,"max_fen":1000}\n')
        self.ledger.chmod(0o600)
        self.profile = root / "allowed"
        self.req = command()
        self.cfg = dict(
            scope="synthetic-work",
            team="SHA-A",
            roles=["duty"],
            questions=[fingerprint(self.req["question"])],
            limits=dict(member=1),
            key_file=str(root / "not-a-key"),
            ledger=str(self.ledger),
        )
        self.profile.write_text(json.dumps(self.cfg))
        self.profile.chmod(0o600)
        self.transport = PersonalTransport(self.profile, "SHA-A")

    def scenario(self, hook=lambda: None):
        provider = self.transport

        class Transport:
            def propose(self, skill, context):
                if not provider.allowed(skill.tool, context):
                    raise Unavailable("指令超出范围。")
                hook()
                provider.ledger.reserve("private-request", 430, skill.tool, provider.provider.batch)
                raise TimeoutError

        assistance.work_once(Transport(), provider)

    def test_metering_and_unconfirmed_response(self):
        su = self.su
        pk = api(su, "start", **self.req)["id"]
        self.scenario()
        self.assertEqual(Run.objects.get(pk=pk).state, "unknown")
        self.assertEqual(Invocation.objects.get().usage["billed"], "unknown")
        self.assertFalse(assistance.work_once(Reader(), self.transport))
        api(su, "start", **command())
        self.scenario()
        entries = [json.loads(x) for x in self.ledger.read_text().splitlines()]
        self.assertEqual(len(entries), 2)
        ticket = entries[-1]
        self.assertEqual((ticket["member"], ticket["run"], ticket["tool"]), (su.id, pk, "review_work"))
        self.assertNotIn(self.req["question"], self.ledger.read_text())

    def test_withdraw_after_start_before_reservation(self):
        api(self.su, "start", **self.req)
        self.scenario(lambda: intake.configure("SHA-A", enabled=True, model=False))
        self.assertFalse(Invocation.objects.exists())
        self.assertEqual(len(self.ledger.read_text().splitlines()), 1)

    def test_stop_background_proposal_and_keep_business_responsibility(self):
        intake.collect("SHA-A", pair())
        doc = Reading.objects.order_by("document__recorded_at").first()
        task = rows(self.su)[0]

        def take(who):
            doc.refresh_from_db()
            act(who, "intake.takeover", dict(id=str(doc.pk), version=doc.version, reason="本人接管"))

        with self.assertRaises(Problem):
            take(self.p["lin"])
        me = self.su

        class Held(Reader):
            def propose(self, *args):
                take(me)
                return super().propose(*args)

        reading.step("SHA-A", Held())
        doc.refresh_from_db()
        self.assertEqual((doc.state, doc.result, doc.usage["tokens"]), ("stopped", {}, 30))
        self.assertEqual(rows(me)[0]["owner_id"], task["owner_id"])
        self.assertFalse(api(self.p["lin"], "activity")["readings"])
        self.assertIn("stopped", [r["state"] for r in api(me, "activity")["readings"]])
