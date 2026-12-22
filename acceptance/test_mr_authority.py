# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""The same fictional letter, differing only in personal authority and timing."""

from django.test import TestCase

from core import access
from core.contracts import Problem
from core.models import Event, Member
from dev.scenario import act, clock
from modules.mailroom.models import Reading
from runtime import intake, reading, operations
from .test_channel import Folder, message, setup
from .test_reading import Reader


def consent(person, until=None):
    return act(
        person,
        "intake.delegate",
        {
            "until": until.isoformat() if until else None,
            "reason": "仅本人的当班客户询价" if until else "不再委托",
        },
    )


class Named(TestCase):
    def setUp(self):
        self.people = setup()
        self.su = self.people["su"]
        self.engine = Reader()
        intake.collect("SHA-A", Folder(message("询价 AC-921", "浦东空运 毛重 120 kg，1.3 方")))

    def test_mailbox_only_and_unqualified_staff(self):
        # Remove the explicit fixture, as on a migrated office with no prior personal grant.
        Member.objects.filter(pk=self.su.pk).update(read_mandate={})
        for role in ["xu", "zhou", "tang", "b"]:
            with self.assertRaises(Problem):
                consent(self.people[role], clock("11:00"))
        self.assertFalse(reading.step("SHA-A", self.engine))
        self.assertEqual((Reading.objects.get().state, self.engine.requests), ("off", 0))

    def test_expiry_before_claim_and_explicit_grant_version(self):
        receipt = consent(self.su, clock("10:31"))
        self.assertEqual(receipt["kind"], "mandate")
        clock("10:31", advance=True)
        self.assertFalse(reading.step("SHA-A", self.engine))
        self.assertEqual(self.engine.requests, 0)

    def test_technical_actor_separate_from_person_and_revocation_hides_candidate(self):
        consent(self.su, clock("11:00"))
        self.assertTrue(reading.step("SHA-A", self.engine))
        item = Reading.objects.get()
        event = Event.objects.filter(kind="reading").last()
        self.assertEqual(event.receipt.role, "receiver")
        self.assertEqual(event.after["principal"]["user"], self.su.id)
        self.assertEqual(item.scope["principal"]["purpose"], "propose_intake")
        self.assertNotIn("principal", self.engine.context)
        consent(self.su)
        consent(self.su, clock("11:10"))
        with access.principal(self.su.user) as actor:
            result = operations.query(actor, {"topic": "intake"})["rows"][0]["materials"][0]
            self.assertFalse(result["reading"]["result"])
            self.assertTrue(result["locations"])

    def test_withdraw_at_network_boundary_or_after_request(self):
        consent(self.su, clock("11:00"))
        ticket = reading.claim("SHA-A")
        self.assertTrue(reading._permitted("SHA-A", ticket))
        consent(self.su)
        self.assertFalse(reading._permitted("SHA-A", ticket))
        reading._finish("SHA-A", ticket, "ready", "late", {"items": [1]}, {"tokens": 47})
        run = Reading.objects.get()
        self.assertEqual((run.state, run.result, run.usage["tokens"]), ("stale", {}, 47))

    def test_the_same_original_requires_every_current_owner(self):
        from core.models import Job
        from modules.inquiry.models import Demand
        from core import jobs

        first = Demand.objects.get()
        with access.principal(self.su.user) as actor:
            other = jobs.open_job(actor, "inquiry", self.people["lin"], clock("09:01"))
        Demand.objects.create(job=other, materials=first.materials, reference="CA-923")
        consent(self.people["lin"], clock("11:30"))
        self.assertFalse(reading.step("SHA-A", self.engine))
        self.assertEqual((Job.objects.count(), self.engine.requests), (2, 0))

    def test_substitute_has_no_old_grant(self):
        act(
            self.people["chen"],
            "team.suspend",
            {"member": self.su.id, "substitute": self.people["chen"].id, "reason": "离岗"},
        )
        self.assertFalse(reading.step("SHA-A", self.engine))
        self.assertEqual(self.engine.requests, 0)
