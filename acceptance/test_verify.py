# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from django.test import TestCase, override_settings

from core.contracts import Problem
from core.models import Event
from dev.scenario import seed, act, attach, clock, intake
from .test_inquiry import post, session


class Verify(TestCase):
    def setUp(self):
        self.people = seed()
        self.su = self.people["su"]
        self.c = session(self.su)
        self.uid = act(self.su, "inquiry.register", intake())["object"]

    def get(self):
        return post(self.c, "query", topic="inquiry", object=self.uid).json()["rows"][0]

    def review(self, link, **kw):
        return act(
            self.su,
            "inquiry.verify",
            {
                "id": self.uid,
                "version": self.get()["version"],
                "link": link,
                "reason": "与客户核实服务",
                "accept": [],
                "reject": [],
                **kw,
            },
        )

    @override_settings(GX_HIDDEN=set())
    def test_inconsistent_attachment_even_when_cost_same(self):
        link = attach(self.su, self.uid, 13)["object"]
        self.review(link, accept=["boxes", "volume_cbm"], reject=["gross_kg"])
        q = self.get()
        self.assertIn("gross_kg", q["missing"])
        self.assertNotIn("boxes", q["missing"])
        self.assertEqual(q["checks"]["gross_kg"]["decision"], "rejected")
        with self.assertRaises(Problem):
            self.review(link, accept=["gross_kg"])
        self.review(
            link, accept=["gross_kg"], patch={"gross_kg": "125"}, resolution="电话确认以装箱单为准"
        )
        q = self.get()
        self.assertEqual(q["gross_kg"], "125.000")
        self.assertIn("cargo", q["missing"])
        self.assertEqual(q["checks"]["gross_kg"]["decision"], "corrected")
        self.assertEqual(
            Event.objects.get(kind="inquiry", object=self.uid, version=q["version"]).before["gross_kg"],
            "120.000",
        )
        with self.assertRaises(Problem):
            self.review(link, accept=["boxes"], patch={"boxes": 99})
        with self.assertRaises(Problem):
            self.review(link, accept=["volume_cbm"], reject=["volume_cbm"])

    def test_first_response_clock_and_promise(self):
        auto = attach(self.su, self.uid, 2)["object"]

        def record(link):
            act(
                self.su,
                "inquiry.reply",
                {
                    "id": self.uid,
                    "version": self.get()["version"],
                    "link": link,
                    "promise_due": clock("14:00").isoformat(),
                    "reason": "核对已发记录",
                },
            )

        with self.assertRaises(Problem):
            record(auto)
        clock("10:40", advance=True)
        real = attach(self.su, self.uid, 6)["object"]
        record(real)
        row = self.get()
        self.assertEqual(row["response_minutes"], {"before": 90, "after": 10, "total": 100})
        self.assertEqual(row["promise_due"], clock("14:00").isoformat())
        self.assertEqual(row["due_at"], clock("11:00").isoformat())
        with self.assertRaises(Problem):
            record(real)
