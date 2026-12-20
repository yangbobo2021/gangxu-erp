# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from decimal import Decimal
from django.test import SimpleTestCase, TestCase

from core.contracts import Problem
from dev.journey import row, offered, review
from dev.scenario import act, attach, seed, clock
from .test_inquiry import session, post


class Money(SimpleTestCase):
    def test_ceiling_boundary(self):
        from modules.procurement.domain import cost

        self.assertEqual(
            cost("120", "1.30", 6000, "2.50", "20.00"), (217, Decimal("542.50"), Decimal("562.50"))
        )
        self.assertEqual(cost("10", "1.2", 6000, "2.50", "20.00")[0], 200)
        self.assertEqual(cost("200.001", "1.2", 6000, "2.50", "20.00")[0], 201)


class Compare(TestCase):
    def setUp(self):
        self.people = seed()
        self.uid, self.other = offered(self.people)
        self.buyer = self.people["zhou"]
        self.lin = self.people["lin"]
        self.c = session(self.buyer)

    def rows(self):
        return post(self.c, "query", topic="compare", object=self.uid).json()["rows"]

    def op(self, action, offer, person=None):
        return act(
            person or self.buyer,
            action,
            {
                "id": self.uid,
                "version": row(self.buyer, self.uid)["version"],
                "link": offer["link"],
                "reason": "按客户条件复核",
            },
        )

    def test_buying_gate_and_weight_change(self):
        a, b, c = self.rows()
        self.assertEqual(
            (a["code"], a["chargeable"], a["cost"], b["cost"]), ("A-71", 217, "562.50", "627.60")
        )
        self.assertEqual(Decimal(b["cost"]) - Decimal(a["cost"]), Decimal("65.10"))
        self.assertIsNone(c["cost"])
        with self.assertRaises(Problem):
            self.op("buy.check", c)
        with self.assertRaises(Problem):
            self.op("buy.select", b)
        self.op("buy.check", b)
        with self.assertRaises(Problem):
            self.op("buy.select", b, self.lin)
        chosen = self.op("buy.select", b)
        self.assertEqual(chosen["kind"], "selection")
        self.assertTrue(self.rows()[1]["selected"])
        clock("11:30", advance=True)
        link = attach(self.lin, self.uid, 10)["object"]
        self.assertFalse(any(r["eligible"] or r["selected"] for r in self.rows()))
        with self.assertRaises(Problem):
            self.op("buy.select", b)
        clock("11:40", advance=True)
        review(self.lin, self.uid, link, ["gross_kg"], {"gross_kg": "245"})
        x, y, _ = self.rows()
        self.assertEqual((x["chargeable"], x["cost"], y["cost"]), (245, "632.50", "706.00"))
        self.assertFalse(y["checked"])
        self.op("buy.check", y)
        self.op("buy.select", y)
        clock("18:00", 15, advance=True)
        self.assertFalse(self.rows()[1]["eligible"])
        with self.assertRaises(Problem):
            self.op("buy.select", y)

    def test_review_gate_and_upper_bound(self):
        from modules.inquiry.models import Inquiry

        a = self.rows()[0]
        Inquiry.objects.filter(pk=self.uid).update(gross_kg=Decimal("300.001"))
        self.assertFalse(self.rows()[0]["eligible"])
        with self.assertRaises(Problem):
            self.op("buy.check", a)
        Inquiry.objects.filter(pk=self.uid).update(gross_kg=120, checks={})
        with self.assertRaises(Problem):
            self.op("buy.check", a)
