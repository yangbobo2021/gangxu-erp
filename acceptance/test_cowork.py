# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from django.test import TestCase

from core.access import principal
from core.contracts import Problem
from core.models import Receipt
from dev.journey import drafted
from dev.scenario import attach, clock, seed
from runtime import assistance as jobs, cowork
from .doubles import Reply


ASK = "看一下乙的成本，销售是谁？把售价先填868，别发。"
PROPOSAL = {
    "goals": [
        {"part": "看一下乙的成本", "tasks": ["compare"]},
        {"part": "销售是谁", "tasks": ["owner"]},
        {"part": "把售价先填868", "tasks": ["prefill"]},
        {"part": "别发", "tasks": ["hold"]},
    ],
    "tab": "compare",
    "codes": ["B-29"],
    "panels": ["offers", "terms", "costs"],
    "columns": ["code", "cost", "issues"],
    "sort": "days",
    "sale": "868",
}


class Collaboration(TestCase):
    def setUp(self):
        self.people = seed()
        self.uid, self.other = drafted(self.people)
        self.before = Receipt.objects.count()

    def use(self, call, body, who="lin"):
        with principal(self.people[who].user) as a:
            return call(a, body)

    def ask(self, data=PROPOSAL, text=ASK, key="k", who="lin"):
        state = self.use(cowork.resume, {"inquiry": self.uid}, who)
        job = self.use(
            jobs.start,
            {
                "inquiry": self.uid,
                "key": key,
                "intent": "plan",
                "question": text,
                "tab": "summary",
                "revision": state["revision"],
                "basis": state["basis"],
            },
            who,
        )
        core = Reply(data)
        self.assertTrue(jobs.work_once(core))
        return self.use(jobs.progress, {"id": job["id"]}, who), core

    def test_report_only_after_render_and_restore(self):
        run, core = self.ask()
        self.assertEqual(run["state"], "ready")
        self.assertIn("总成本", core.last)
        self.assertIsNone(run["landing"])
        view = run["result"]["view"]
        self.assertEqual(view["working"]["sale"], "868.00")
        self.assertIn("林悦", str(run["result"]["cards"]))
        self.assertIn("627.60", str(run["result"]["cards"]))
        body = {"id": run["id"], "observed": view}
        with self.assertRaises(Problem):
            self.use(cowork.land, body | {"observed": view | {"tab": "drafts"}})
        with self.assertRaises(Problem):
            self.use(cowork.land, body, "zhou")
        ready = self.use(cowork.land, body)
        self.assertEqual(ready, self.use(cowork.land, body))
        self.assertEqual(ready["revision"], 1)
        edited = view | {"working": view["working"] | {"sale": "891.70"}}
        cmd = {"inquiry": self.uid, "revision": 1, "basis": ready["basis"], "view": edited}
        self.use(cowork.sync, cmd)
        with self.assertRaises(Problem):
            self.use(cowork.sync, cmd | {"view": view})
        r, c = self.ask({"goals": [{"part": "我填了多少", "tasks": ["readback"]}]}, "我填了多少", "r")
        self.assertIn("891.70", c.last)
        self.assertIn("891.70", str(r["result"]["cards"]))
        self.assertEqual(self.before, Receipt.objects.count())

    def test_missing_parts_undeclared_columns_and_role(self):
        job, _ = self.ask(PROPOSAL | {"goals": PROPOSAL["goals"][:1], "sale": None})
        self.assertIn("销售是谁", str(job["result"]["unanswered"]))
        for n, patch in enumerate(
            [{"columns": ["cost", "private"]}, {"sale": "999"}, {"codes": ["missing"]}]
        ):
            r, _ = self.ask(PROPOSAL | patch, key=str(n))
            self.assertNotEqual(r["state"], "ready")
            self.assertNotIn("result", r)
        r, c = self.ask({"goals": [{"part": "有运价吗", "tasks": ["compare"]}]}, "有运价吗", "o", "su")
        self.assertNotIn("627.60", str(r))
        self.assertNotIn("627.60", c.last)
        self.assertNotIn("总成本", c.last)
        self.assertIn("权限", str(r["result"]["cards"]))
        self.assertEqual(self.before, Receipt.objects.count())

    def test_changed_after_proposal(self):
        r, _ = self.ask()
        clock("11:30", advance=True)
        attach(self.people["lin"], self.uid, 10)
        self.assertEqual(self.use(jobs.progress, {"id": r["id"]})["state"], "stale")
        with self.assertRaises(Problem):
            self.use(cowork.land, {"id": r["id"], "observed": r["result"]["view"]})
        saved = self.use(cowork.resume, {"inquiry": self.uid})
        self.assertIsNone(saved["view"])
