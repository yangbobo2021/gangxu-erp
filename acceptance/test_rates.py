# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from django.test import TestCase

from dev.scenario import act, clock, seed
from .test_inquiry import post, session


class Rates(TestCase):
    def setUp(self):
        from dev.journey import offered

        self.people = seed()
        self.uid, self.other = offered(self.people)
        self.c = session(self.people["zhou"])

    def offers(self):
        result = post(self.c, "query", topic="rates", object=self.uid)
        self.assertEqual(result.status_code, 200, result.content[:200])
        return {r["code"]: r for r in result.json()["rows"]}

    def test_full_list_and_end_instant(self):
        self.assertEqual(set(self.offers()), {"A-71", "B-29", "C-03"})
        a, b, c = (self.offers()[code] for code in ("A-71", "B-29", "C-03"))
        self.assertTrue(a["applicable"] and b["applicable"])
        self.assertEqual((a["per_kg"], b["per_kg"], a["security"]), ("2.50", "2.80", "20.00"))
        self.assertFalse(c["applicable"])
        self.assertIn("服务范围不同", c["issues"])
        self.assertEqual(str(a["upper"]), "300")
        clock("17:59", 15, advance=True)
        self.assertTrue(self.offers()["B-29"]["applicable"])
        clock("18:00", 15, advance=True)
        self.assertIn("回价过期", self.offers()["B-29"]["issues"])
        clock("18:01", 15, advance=True)
        self.assertFalse(self.offers()["A-71"]["applicable"])

    def test_current_source_and_audience(self):
        from modules.procurement.models import Supplier

        original = self.offers()["A-71"]
        self.assertEqual(
            post(session(self.people["tang"]), "export", topic="rates", object=self.uid).status_code, 403
        )
        self.assertEqual(post(self.c, "query", topic="rates", object=self.other).json()["rows"], [])
        Supplier.objects.filter(code="A").update(customer="A-X")
        self.assertIn("客户不适用", self.offers()["A-71"]["issues"])
        act(
            self.people["zhou"],
            "mail.unlink",
            {"id": original["link"], "version": original["link_version"], "reason": "错配"},
        )
        self.assertNotIn("A-71", self.offers())

    def test_unknown_cost_and_route_are_not_zero(self):
        from modules.mailroom import api as mail
        from modules.procurement import api as procurement
        from dev.journey import row
        from core.access import principal

        with principal(self.people["zhou"].user) as a:
            q = row(self.people["zhou"], self.uid)
            m = next(x for x in mail.rows(a, self.uid) if x["subject"].startswith("A-"))
            missing = m | {"body": m["body"].replace("20.00", "pending")}
            rate = procurement.available(a, q, [missing])[0]
            self.assertFalse(rate["applicable"])
            self.assertIsNone(rate["security"])
            self.assertIn("缺安检费", rate["issues"])
            for k, v in [
                ("route", "PVG-CDG"),
                ("ready_at", "2026-12-30T09:00:00+08:00"),
                ("cargo", "电池"),
            ]:
                self.assertFalse(procurement.available(a, q | {k: v}, [m])[0]["applicable"])
