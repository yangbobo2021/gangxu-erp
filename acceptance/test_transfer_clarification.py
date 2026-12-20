# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""A change of aircraft, a stop and a connecting service are distinct conditions."""

from django.test import TestCase

from core.contracts import Problem
from core.models import Receipt
from dev.journey import make_drafts, row
from dev.scenario import clock, seed
from .transfer import incoming, policy, proof, read, revised


class ClarifyFirst(TestCase):
    def setUp(self):
        self.people = seed()
        self.owner = self.people["lin"]
        self.uid, self.other = revised(self.people)
        make_drafts(self.people, self.uid)
        self.prior = row(self.owner, self.uid)
        self.other_before = row(self.owner, self.other)
        clock("12:30", advance=True)

    def test_partial_scope_or_aircraft_wording_never_confirms_a_whole_route(self):
        for n, phrase in enumerate(
            (
                "抵达法兰克福前不能换飞机",
                "允许经停不换机",
                "同航班号如需换机则不接受",
                "仅前半程禁止中转",
                "到枢纽以前不得转运",
                "只在第一段禁止中转，后续另议",
            )
        ):
            with self.subTest(phrase=phrase):
                link = incoming(self.owner, self.uid, f"LC-184 {phrase}。", at=f"12:0{n}")
                before = Receipt.objects.count()
                for mode in ("no_transfer", "prefer_direct"):
                    with self.assertRaises(Problem):
                        policy(self.owner, self.uid, link, phrase, mode)
                self.assertEqual(Receipt.objects.count(), before)
                self.assertIn("preference", row(self.owner, self.uid)["missing"])
                self.assertFalse(any(r["eligible"] for r in read(self.owner, self.uid, "compare")))

    def test_recording_an_open_question_requires_new_customer_evidence(self):
        phrase = "不许换机，包括同一航班号"
        doc = incoming(self.owner, self.uid, "LC-184 " + phrase)
        policy(self.owner, self.uid, doc, phrase, "clarify")
        current = row(self.owner, self.uid)
        self.assertEqual(current["transfer_policy"], "clarify")
        self.assertIn("preference", current["missing"])
        self.assertEqual(current["preference"], self.prior["preference"])
        self.assertEqual(current["checks"]["preference"]["excerpt"], phrase)
        self.assertEqual(current["holds"][0]["link"], doc)
        self.assertIn("区段", current["holds"][0]["clarification"])
        self.assertEqual(current["promise_due"], self.prior["promise_due"])
        proof(self.people["zhou"], self.uid)
        self.assertFalse(any(r["applicable"] for r in read(self.owner, self.uid, "rates")))
        self.assertFalse(any(d["current"] for d in read(self.owner, self.uid, "drafts")))
        with self.assertRaises(Problem):
            policy(self.people["chen"], self.uid, doc, phrase, "no_transfer")
        confirmed = "本票全程禁止中转"
        answer = incoming(self.owner, self.uid, "LC-184 再确认，" + confirmed, at="12:25")
        policy(self.owner, self.uid, answer, confirmed)
        self.assertEqual(row(self.owner, self.uid)["holds"], [])
        offers = read(self.owner, self.uid, "compare")
        self.assertEqual([r["code"] for r in offers if r["eligible"]], ["B-29"])
        self.assertFalse(any(r["checked"] or r["selected"] for r in offers))
        self.assertEqual(row(self.owner, self.other), self.other_before)
