# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from django.test import TestCase
from unittest.mock import patch

from core.contracts import Problem
from core.models import Event
from dev.scenario import seed, act, attach, clock
from modules.inquiry.models import Inquiry
from .test_inquiry import post, session


class Changes(TestCase):
    def setUp(self):
        from dev.journey import opening

        self.people = seed()
        self.uid, self.other = opening(self.people)
        self.lin = self.people["lin"]
        self.c = session(self.lin)

    def read(self):
        return post(self.c, "query", topic="inquiry", object=self.uid).json()["rows"][0]

    def test_mid_change_affected_scope(self):
        from dev.journey import review

        before = self.read()
        self.assertFalse(before["missing"])
        other = Inquiry.objects.values().get(pk=self.other)
        clock("11:30", advance=True)
        link = attach(self.lin, self.uid, 10)["object"]
        changed = self.read()
        self.assertGreater(changed["basis"], before["basis"])
        self.assertEqual(changed["gross_kg"], "120.000")
        self.assertIn("gross_kg", changed["missing"])
        self.assertEqual(changed["holds"][0]["link"], link)
        self.assertEqual(changed["promise_due"], clock("14:00").isoformat())
        with self.assertRaises(Problem):
            act(
                self.lin,
                "inquiry.correct",
                {
                    "id": self.uid,
                    "version": before["version"],
                    "reason": "旧预览",
                    "source": "旧资料",
                    "gross_kg": "135",
                },
            )
        clock("11:40", advance=True)
        review(self.lin, self.uid, link, ["gross_kg"], {"gross_kg": "245"})
        after = self.read()
        self.assertEqual((after["gross_kg"], after["holds"], after["missing"]), ("245.000", [], []))
        self.assertEqual(Inquiry.objects.values().get(pk=self.other), other)
        self.assertEqual(
            Event.objects.get(kind="inquiry", object=self.uid, version=before["version"]).after, before
        )

    def test_worker_replays_without_double_writing(self):
        from core import delivery
        from core.models import Dispatch, Followup

        count = Event.objects.count()
        with patch("core.delivery.apply", side_effect=RuntimeError("power cut")):
            with self.assertRaises(RuntimeError):
                delivery.one()
        self.assertTrue(Dispatch.objects.filter(delivered_at=None).exists())
        while delivery.one():
            pass
        self.assertEqual(Followup.objects.count(), 3)
        item = Followup.objects.get(inquiry=self.uid)
        self.assertEqual(item.owner_id, self.lin.id)
        self.assertEqual(item.due_at, clock("14:00"))
        Dispatch.objects.update(delivered_at=None)
        while delivery.one():
            pass
        self.assertEqual(Event.objects.count(), count)
        self.assertEqual(Followup.objects.count(), 3)
        self.assertEqual(Followup.objects.get(pk=item.id).version, item.version)

    def test_lost_original_invalidates_confidence(self):
        from modules.mailroom.models import Link

        link = Link.objects.get(inquiry=self.uid, document__category="client")
        act(self.lin, "mail.unlink", {"id": str(link.pk), "version": 1, "reason": "纠正首份原件"})
        self.assertTrue(self.read()["missing"])
        self.assertEqual(self.read()["owner"], "林悦")
