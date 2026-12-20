# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from django.test import TestCase

from core.contracts import Problem
from dev.scenario import seed, act, attach, clock
from dev.journey import review, row
from .test_inquiry import session, post


class Drafts(TestCase):
    def setUp(self):
        from dev.journey import drafted

        self.people = seed()
        self.uid, self.other = drafted(self.people)
        self.lin = self.people["lin"]
        self.buyer = self.people["zhou"]
        self.client = session(self.lin)

    def rows(self):
        return post(self.client, "query", topic="drafts", object=self.uid).json()["rows"]

    def test_manual_money_and_current_basis(self):
        from dev.journey import make_drafts

        drafts = {r["code"]: r for r in self.rows()}
        self.assertEqual((drafts["A-71"]["profit"], drafts["B-29"]["profit"]), ("305.50", "240.40"))
        b = drafts["B-29"]
        for word in ("868.00", "安检", "未含", "派送", "12-17", "15", "217", "2 天", "付款条件待核"):
            self.assertIn(word, b["customer_text"])
        for word in ("627.60", "2.80", "毛利", "采购", "Birch", "陈岚", "A-71"):
            self.assertNotIn(word, b["customer_text"])
        self.assertEqual(
            post(session(self.people["tang"]), "query", topic="drafts", object=self.uid).status_code, 403
        )
        clock("11:30", advance=True)
        source = attach(self.lin, self.uid, 10)["object"]
        self.assertFalse(any(r["current"] for r in self.rows()))
        clock("11:40", advance=True)
        review(self.lin, self.uid, source, ["gross_kg"], {"gross_kg": "245"})
        make_drafts(self.people, self.uid)
        rows = self.rows()
        self.assertEqual(len(rows), 4)
        current = {r["code"]: r for r in rows if r["current"]}
        self.assertEqual((current["A-71"]["profit"], current["B-29"]["profit"]), ("235.50", "162.00"))
        self.assertEqual(current["A-71"]["delta"]["cost"], "70.00")
        self.assertEqual(current["B-29"]["delta"]["profit"], "-78.40")
        self.assertIn(b["customer_text"], [r["customer_text"] for r in rows])
        clock("16:00", 15, advance=True)
        self.assertFalse(any(r["current"] for r in self.rows()))

    def test_draft_link_cannot_be_confused(self):
        from modules.pricing.models import Draft

        a, b = sorted(self.rows(), key=lambda r: r["code"])
        first = Draft.objects.values().get(pk=a["id"])

        def choose(rate, draft, who=None):
            return act(
                who or self.buyer,
                "buy.select",
                {
                    "id": self.uid,
                    "version": row(self.buyer, self.uid)["version"],
                    "link": rate["link"],
                    "draft": draft["id"],
                    "draft_version": draft["version"],
                    "reason": "仅选乙",
                },
            )

        with self.assertRaises(Problem):
            choose(b, a)
        with self.assertRaises(Problem):
            choose(b, b, self.lin)
        result = choose(b, b)
        self.assertEqual(Draft.objects.values().get(pk=a["id"]), first)
        self.assertEqual(Draft.objects.get(pk=b["id"]).version, 2)
        self.assertEqual([e["object"] for e in result["effects"] if e["kind"] == "draft"], [b["id"]])
        self.assertEqual([r["code"] for r in self.rows() if r["selected"]], ["B-29"])
        with self.assertRaises(Problem):
            choose(b, b)
