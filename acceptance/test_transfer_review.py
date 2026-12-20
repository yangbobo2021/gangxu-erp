# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from django.test import TestCase

from core.contracts import Problem
from core.models import Receipt
from dev.journey import review, row
from dev.scenario import clock, seed
from modules.parties.models import Contact
from .transfer import incoming, policy, read, revised, detach


class CustomerReview(TestCase):
    def setUp(self):
        self.people = seed()
        self.lin = self.people["lin"]
        self.uid, self.other = revised(self.people)
        self.original = row(self.lin, self.uid)["checks"]["preference"]["link"]
        self.hard = "抵达法兰克福前不能换飞机"
        clock("12:20", advance=True)

    def test_mixed_update_needs_both_checks_and_rejects_old_or_inverted_wording(self):
        doc = incoming(self.lin, self.uid, f"LC-184 改为 221 kg。{self.hard}。")
        review(self.lin, self.uid, doc, ["gross_kg"], {"gross_kg": "221"})
        pending = row(self.lin, self.uid)
        self.assertEqual(pending["missing"], ["preference"])
        self.assertFalse(any(r["eligible"] for r in read(self.lin, self.uid, "compare")))
        receipts = Receipt.objects.count()
        for link, quote, mode in [
            (doc, self.hard, "prefer_direct"),
            (doc, "法兰克福", "prefer_direct"),
            (doc, "全程禁止转机", "no_transfer"),
            (self.original, "直达优先", "prefer_direct"),
        ]:
            with self.subTest(quote=quote), self.assertRaises(Problem):
                policy(self.lin, self.uid, link, quote, mode)
        self.assertEqual(Receipt.objects.count(), receipts)
        policy(self.people["chen"], self.uid, doc, self.hard)
        fixed = row(self.lin, self.uid)
        self.assertEqual(fixed["transfer_policy"], "no_transfer")
        self.assertEqual(fixed["gross_kg"], "221.000")
        self.assertEqual(fixed["holds"], [])
        self.assertEqual(fixed["checks"]["preference"]["actor"], self.people["chen"].pk)
        with self.assertRaises(Problem):
            policy(self.lin, self.uid, self.original, "直达优先", "prefer_direct")
        self.assertEqual(row(self.lin, self.uid), fixed)

    def test_late_sources_and_withdrawal_cannot_restore_an_old_decision(self):
        doc = incoming(self.lin, self.uid, f"LC-184 {self.hard}。")
        policy(self.lin, self.uid, doc, self.hard)
        decided = row(self.lin, self.uid)
        old = incoming(self.lin, self.uid, "LC-184 直达优先，接受中转。", at="11:50")
        self.assertEqual(row(self.lin, self.uid), decided)
        with self.assertRaises(Problem):
            policy(self.lin, self.uid, old, "接受中转", "prefer_direct")
        other = row(self.lin, self.other)
        incoming(self.lin, self.other, f"LC-184 {self.hard}。")
        self.assertEqual(row(self.lin, self.other), other)
        detach(self.lin, doc)
        self.assertIn("preference", row(self.lin, self.uid)["missing"])
        self.assertFalse(any(r["eligible"] for r in read(self.lin, self.uid, "compare")))
        with self.assertRaises(Problem):
            review(self.lin, self.uid, self.original, ["preference"])

    def test_simultaneous_conflicts_stay_open_until_resolved(self):
        doc = incoming(self.lin, self.uid, f"LC-184 {self.hard}。")
        relaxed = "允许中转"
        conflicting = incoming(self.lin, self.uid, f"LC-184 {relaxed}。")
        with self.assertRaises(Problem):
            policy(self.lin, self.uid, doc, self.hard)
        with self.assertRaises(Problem):
            policy(self.lin, self.uid, conflicting, relaxed, "prefer_direct")
        self.assertIn("preference", row(self.lin, self.uid)["missing"])
        detach(self.lin, conflicting)
        policy(self.lin, self.uid, doc, self.hard)
        self.assertEqual(row(self.lin, self.uid)["transfer_policy"], "no_transfer")

    def test_wrong_sender_and_contact_without_amendment_authority(self):
        impostor = incoming(self.lin, self.uid, f"LC-184 {self.hard}。", sender="other@lc-paper.example")
        with self.assertRaises(Problem):
            policy(self.lin, self.uid, impostor, self.hard)
        detach(self.lin, impostor)
        doc = incoming(self.lin, self.uid, f"LC-184 {self.hard}。")
        for role in ("b", "su", "zhou", "tang"):
            with self.subTest(role=role), self.assertRaises(Problem):
                policy(self.people[role], self.uid, doc, self.hard)
        Contact.objects.filter(account__code="A-017").update(roles=["inquire"])
        with self.assertRaises(Problem):
            policy(self.lin, self.uid, doc, self.hard)
        self.assertIn("preference", row(self.lin, self.uid)["missing"])
