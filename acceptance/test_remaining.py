# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""The next person should only see the unresolved part of a compound hold."""

from django.test import TestCase

from core.models import Event
from dev.journey import drafted, review, row
from dev.scenario import clock, seed
from .transfer import detach, incoming, read


class PartialResolution(TestCase):
    def setUp(self):
        people = seed()
        self.uid, self.other = drafted(people)
        self.owner = people["lin"]
        clock("13:00", advance=True)
        self.before = row(self.owner, self.other)
        incoming(self.owner, self.uid, "LC-184 毛重在复称，暂停核价。")
        self.original = self.issue()
        self.assertIn("明确数量", self.original["clarification"])
        self.assertIn("恢复核价", self.original["clarification"])

    def issue(self):
        (single,) = row(self.owner, self.uid)["holds"]
        return single

    def resolve(self, what, at):
        qty = what == "weight"
        body = "LC-184 确认毛重 133 kg。" if qty else "LC-184 客户明确可以继续核价。"
        doc = incoming(self.owner, self.uid, body, at=at)
        if qty:
            review(self.owner, self.uid, doc, ["gross_kg"], {"gross_kg": "133"})
        else:
            review(self.owner, self.uid, doc, [], resume_pricing=True)
        return doc

    def test_only_price_remains_then_evidence_is_withdrawn(self):
        self.resolve("weight", "12:15")
        self.assert_price_only()
        released = self.resolve("price", "12:25")
        self.assertFalse(row(self.owner, self.uid)["holds"])
        detach(self.owner, released)
        self.assert_price_only()

    def assert_price_only(self):
        issue = self.issue()
        self.assertEqual(issue["fields"], ["pricing"])
        self.assertIn("恢复核价", issue["clarification"])
        self.assertNotIn("明确数量", issue["clarification"])
        self.assertTrue(
            any(self.original in e.after.get("holds", []) for e in Event.objects.filter(kind="inquiry"))
        )
        self.assertEqual(row(self.owner, self.other), self.before)

    def test_only_weight_remains_until_it_is_confirmed(self):
        self.resolve("price", "12:15")
        issue = self.issue()
        self.assertEqual(issue["fields"], ["gross_kg"])
        self.assertIn("明确数量", issue["clarification"])
        self.assertNotIn("恢复核价", issue["clarification"])
        self.assertFalse(any(r["eligible"] for r in read(self.owner, self.uid, "compare")))
        self.resolve("weight", "12:23")
        self.assertFalse(row(self.owner, self.uid)["holds"])
        self.assertEqual(row(self.owner, self.other), self.before)
