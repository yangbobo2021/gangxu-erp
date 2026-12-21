# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""The service has no inquiry identifier, no web session and no staff permissions."""

from datetime import timedelta
import json

from django.test import TestCase
from django.utils import timezone

from core.agent import Answer
from core.models import Job
from dev.scenario import act
from modules.inquiry.models import Inquiry
from modules.mailroom.models import Reading
from runtime import intake, reading
from .test_channel import Folder, message, setup


class Reader:
    name = "test"
    requests = 0

    def propose(self, skill, context):
        self.requests += 1
        self.context = context
        return Answer(
            dict(
                items=[
                    dict(field="gross_kg", source="body", value="120", quote="120 kg"),
                    dict(field="gross_kg", source="body", value="25", quote="25 lb"),
                    dict(field="cargo", source="body", value="鲜花", quote="鲜花"),
                    dict(field="volume_cbm", source="body", value="1.3", quote="1.3 方"),
                ]
            ),
            {"tokens": 30},
        )


class ReadingFlow(TestCase):
    def setUp(self):
        self.people = setup()
        self.raw = message("询价 AC-912", "浦东空运 毛重 120 kg，1.3 方，样品净重 25 lb。")
        self.folder = Folder(self.raw)

    def test_no_inquiry_or_actor_needed_and_only_verified_values_surface(self):
        intake.collect("SHA-A", self.folder)
        engine = Reader()
        self.assertTrue(reading.step("SHA-A", engine))
        self.assertFalse(reading.step("SHA-A", engine))
        self.assertEqual(engine.requests, 1)
        self.assertNotIn("he.cheng", json.dumps(engine.context))
        run = Reading.objects.get()
        self.assertEqual(run.state, "ready")
        self.assertEqual([x["value"] for x in run.result["items"]], ["120", "1.3"])
        self.assertEqual(len(run.result["invalid"]), 2)
        self.assertFalse(Inquiry.objects.filter(team_id="SHA-A").exists())
        self.assertEqual(Job.objects.get().owner_id, self.people["su"].id)

    def test_crash_after_reservation_and_recovery(self):
        intake.collect("SHA-A", self.folder)
        leased = reading.claim("SHA-A")
        self.assertTrue(leased)
        Reading.objects.update(started=timezone.now() - timedelta(minutes=5))
        engine = Reader()
        reading.step("SHA-A", engine)
        self.assertEqual(engine.requests, 0)
        self.assertEqual(Reading.objects.get().state, "unknown")
        self.assertFalse(reading.step("SHA-A", engine))

    def test_revoked_in_flight_cannot_return_values(self):
        intake.collect("SHA-A", self.folder)

        class Late(Reader):
            def propose(self, *args):
                intake.configure("SHA-A", enabled=False, model=False)
                return super().propose(*args)

        reading.step("SHA-A", Late())
        run = Reading.objects.get()
        self.assertEqual((run.state, run.result), ("stale", {}))
        self.assertEqual(run.usage["tokens"], 30)
        self.assertEqual(Job.objects.get().version, 1)

    def test_old_owner_removed_and_restricted_body_never_in_context(self):
        protected = message("账单 LC-392", "invoice EUR 244")
        intake.collect("SHA-A", Folder(protected, self.raw))
        engine = Reader()
        people = self.people

        def replace(*args):
            act(
                people["chen"],
                "team.suspend",
                {
                    "member": people["su"].id,
                    "substitute": people["chen"].id,
                    "reason": "换岗",
                },
            )
            return Reader.propose(engine, *args)

        engine.propose = replace
        reading.step("SHA-A", engine)
        reading.step("SHA-A", engine)
        self.assertNotIn("244", str(engine.context["sources"]))
        self.assertEqual(engine.requests, 1)
        self.assertEqual(set(Reading.objects.values_list("state", flat=True)), {"isolated", "stale"})

    def test_unknown_payment_is_not_retried_by_polling(self):
        class Timeout(Reader):
            def propose(self, *args):
                self.requests += 1
                raise TimeoutError

        engine = Timeout()
        intake.collect("SHA-A", self.folder)
        reading.step("SHA-A", engine)
        intake.collect("SHA-A", self.folder)
        reading.step("SHA-A", engine)
        self.assertEqual(Reading.objects.get().state, "unknown")
        self.assertEqual(engine.requests, 1)
