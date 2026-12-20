# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Additional public counterexamples use fictional values unrelated to withheld evidence."""

from django.test import TestCase
from core.contracts import Problem
from core.models import Receipt
from dev.journey import drafted, review, row, make_drafts
from dev.scenario import act, clock, seed
from modules.parties.models import Contact
from .transfer import incoming, read


class Amendments(TestCase):
    def setUp(self):
        self.people = seed()
        self.seller = self.people["lin"]
        self.buyer = self.people["zhou"]
        self.uid, self.other = drafted(self.people)
        self.neighbor = row(self.seller, self.other)
        self.initial = self.state()
        clock("13:01", advance=True)

    def state(self):
        return row(self.seller, self.uid)

    def accept(self, link, value):
        review(
            self.seller, self.uid, link, ["gross_kg"], {"gross_kg": value}, resolution="经办人核对来件"
        )

    def message(self, text, at="12:10", **options):
        return incoming(self.seller, self.uid, "LC-184 本批" + text, at=at, **options)

    def blocked(self):
        self.assertFalse(any(r["eligible"] for r in read(self.buyer, self.uid, "compare")))
        self.assertFalse(any(d["current"] for d in read(self.seller, self.uid, "drafts")))
        self.assertEqual(self.neighbor, row(self.seller, self.other))
        for k in ("owner", "promise_due"):
            self.assertEqual(self.state()[k], self.initial[k])

    def conflict(self, values):
        docs = [self.message("调整重量为 " + value + " kg。") for value in values]
        before = Receipt.objects.count()
        for doc, value in zip(docs, values, strict=True):
            with self.subTest(value=value), self.assertRaises(Problem):
                self.accept(doc, value)
        self.assertEqual(Receipt.objects.count(), before)
        self.assertEqual(self.state()["gross_kg"], "120.000")
        self.assertEqual({h["link"] for h in self.state()["holds"]}, set(docs))
        self.blocked()
        fresh = self.message("复核后按 238 kg 办理。", "12:11")
        self.accept(fresh, "238")
        self.assertFalse(self.state()["missing"])
        make_drafts(self.people, self.uid, codes=["B-29"])

    def test_tied_amendments(self):
        self.conflict(["230", "260"])

    def test_tied_amendments_reversed(self):
        self.conflict(["260", "230"])

    def test_tie_with_already_reviewed_value(self):
        old = self.message("重量请改到 233 kg。")
        self.accept(old, "233")
        other = self.message("确认毛重 120 kg。")
        for doc, val in [(old, "233"), (other, "120")]:
            with self.assertRaises(Problem):
                self.accept(doc, val)
        self.blocked()

    def test_hold_weight_without_new_quantity(self):
        doc = self.message("毛重正在复称，先暂停按原数字核价。")
        self.assertEqual(self.state()["missing"], ["gross_kg"])
        self.assertEqual(self.state()["holds"][0]["fields"], ["gross_kg", "pricing"])
        self.assertEqual(self.state()["checks"]["preference"], self.initial["checks"]["preference"])
        with self.assertRaises(Problem):
            self.accept(doc, "120")
        self.blocked()
        fresh = self.message("毛重复核后仍为 120 kg。", "12:15")
        self.accept(fresh, "120")
        self.assertEqual(self.state()["holds"][0]["fields"], ["pricing"])
        self.assertNotIn("gross_kg", self.state()["missing"])
        self.blocked()
        allow = self.message("可以继续核价。", "12:25")
        review(self.seller, self.uid, allow, [], resume_pricing=True)
        self.assertFalse(self.state()["holds"])

    def test_quantity_only_wait_does_not_change_pricing_scope(self):
        self.message("毛重正在复称，当前数字尚未核实。")
        self.assertEqual(self.state()["holds"][0]["fields"], ["gross_kg"])
        self.blocked()
        proof = self.message("毛重复核后仍为 120 kg。", "12:15")
        self.accept(proof, "120")
        self.assertFalse(self.state()["holds"])
        make_drafts(self.people, self.uid, codes=["B-29"])

    def test_unknown_sender_cannot_change_measurements(self):
        doc = self.message("只改重量到 252 kg。", sender="other@warehouse.example")
        with self.assertRaises(Problem):
            self.accept(doc, "252")
        self.blocked()

    def revoke(self):
        Contact.objects.filter(account__code="A-017").update(roles=["inquire"])
        act(
            self.seller,
            "party.confirm",
            {
                "inquiry": self.uid,
                "link": self.initial["checks"]["cargo"]["link"],
                "reason": "复核权限变更后的身份",
            },
        )

    def test_inquiry_only_contact(self):
        self.revoke()
        self.assertTrue(any(r["eligible"] for r in read(self.buyer, self.uid, "compare")))
        doc = self.message("现改毛重 262 kg，16 箱，体积 1.9 m³。")
        for key, val in [("gross_kg", "262"), ("volume_cbm", "1.9"), ("boxes", 16)]:
            with self.subTest(field=key), self.assertRaises(Problem):
                review(self.seller, self.uid, doc, [key], {key: val})
        self.blocked()

    def test_revocation_after_amendment_prevents_renewed_purchase(self):
        doc = self.message("最新毛重 252 kg。")
        self.accept(doc, "252")
        make_drafts(self.people, self.uid, codes=["B-29"])
        self.revoke()
        self.blocked()
        with self.assertRaises(Problem):
            make_drafts(self.people, self.uid, codes=["B-29"])
