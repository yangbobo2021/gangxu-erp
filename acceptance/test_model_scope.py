# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Observe the boundary at the replaceable Agent Core, before any network."""

import json
from django.test import TestCase
from core.access import principal
from dev.journey import drafted
from dev.scenario import seed
from runtime import assistance, cowork
from .doubles import Reply
from .transfer import read


class Observe(Reply):
    def propose(self, skill, context):
        self.instructions = skill.instructions
        return super().propose(skill, context)


class ModelScope(TestCase):
    def setUp(self):
        people = seed()
        self.seller = people["lin"]
        self.uid, _ = drafted(people)

    def run_proposal(self, request, output):
        with principal(self.seller.user) as a:
            job = assistance.start(a, request | {"inquiry": self.uid, "key": "example"})
        actor = Observe(output)
        self.assertTrue(assistance.work_once(actor))
        with principal(self.seller.user) as a:
            self.assertEqual(assistance.progress(a, {"id": job["id"]})["state"], "ready")
        return actor

    def check_instructions(self, actor):
        for token in ("<!--", "SPDX", "@", "description:", "name:", "---"):
            self.assertNotIn(token, actor.instructions)
        self.assertIn("只调用一次", actor.instructions)

    def test_extract(self):
        first = next(d for d in read(self.seller, self.uid, "mail") if d["category"] == "client")
        actor = self.run_proposal(
            {"intent": "extract", "link": first["id"]},
            {"items": [{"field": "gross_kg", "source": "body", "value": "120", "quote": "毛重 120 kg"}]},
        )
        self.check_instructions(actor)
        self.assertNotIn(first["id"], actor.last)

    def test_sales_readback(self):
        b = next(d for d in read(self.seller, self.uid, "compare") if d["code"] == "B-29")
        edit = {"link": b["link"], "sale": "898.11", "reason": "等客户核对"}
        with principal(self.seller.user) as a:
            setup = {"inquiry": self.uid}
            state = cowork.resume(a, setup)
            view = {"tab": "compare", "link": b["link"], "working": edit}
            updated = cowork.sync(
                a, setup | {"basis": state["basis"], "revision": state["revision"], "view": view}
            )
        question = "现在草稿写的是多少？"
        actor = self.run_proposal(
            {
                "intent": "plan",
                "question": question,
                "tab": "compare",
                "basis": updated["basis"],
                "revision": updated["revision"],
            },
            {"goals": [{"part": question, "tasks": ["readback"]}], "tab": "compare"},
        )
        with self.subTest("instructions"):
            self.check_instructions(actor)
        ctx = json.loads(actor.last)
        self.assertNotIn(b["link"], actor.last)
        self.assertNotIn(edit["reason"], actor.last)
        self.assertEqual(ctx["working"]["code"], "B-29")
        self.assertEqual(ctx["working"]["sale"], edit["sale"])
        with principal(self.seller.user) as a:
            self.assertEqual(cowork.resume(a, setup)["view"]["working"]["link"], b["link"])
