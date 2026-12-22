# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""A confirmed comparison, personal edit, contextual follow-up and a change of subject."""

import json
from uuid import uuid4
from django.test import TestCase

from core.models import Receipt
from runtime import assistance, cowork
from . import test_cowork
from .test_mr_comparison import paired, proposal
from .test_read_plan import Observe


class FollowUp(TestCase):
    use = test_cowork.Collaboration.use
    ask = test_cowork.Collaboration.ask

    def setUp(self):
        test_cowork.Collaboration.setUp(self)
        parts = paired()
        r, _ = self.ask(
            proposal(parts, prefill_code="B-29", sale="901.30"), "".join(t for t, _ in parts)
        )
        self.view = r["result"]["view"]
        self.use(cowork.land, dict(id=r["id"], observed=self.view))
        status = self.use(cowork.resume, dict(inquiry=self.uid))
        self.view["working"]["sale"] = "903.36"
        self.state = self.use(
            cowork.sync,
            dict(inquiry=self.uid, basis=status["basis"], revision=status["revision"], view=self.view),
        )

    def follow(
        self, question="接着核对屏幕内这组的天数和采购经办人。", *, tab="compare", part="Q2", codes=()
    ):
        req = dict(
            inquiry=self.uid,
            intent="plan",
            key=uuid4().hex,
            question="保留手中的编辑。" + question,
            tab=tab,
            revision=self.state["revision"],
            basis=self.state["basis"],
        )
        pk = self.use(assistance.start, req)["id"]
        data = proposal(
            [("", ["keep_draft"]), ("", ["compare", "owner", "arrange"])],
            codes=list(codes),
            columns=["code", "days", "checked_by"],
        )
        if part:
            data["displayed_part"] = part
        core = Observe(data)
        self.assertTrue(assistance.work_once(core))
        self.assertEqual(Receipt.objects.count(), self.before)
        return self.use(assistance.progress, dict(id=pk)), core

    def test_group_not_highlight_or_edit_target(self):
        run, core = self.follow()
        self.assertEqual(json.loads(core.last)["displayed"], ["A-71", "B-29"])
        self.assertIn("displayed_part", core.schema["properties"])
        self.assertEqual(run["state"], "ready")
        r = run["result"]
        self.assertFalse(r["unanswered"])
        self.assertNotIn("C-03", str(r))
        for token in ("B-29", "A-71", "4 天", "2 天", "核价经办人"):
            self.assertIn(token, str(r["cards"]))
        view = r["view"]
        self.assertEqual(view["layout"]["members"], ["A-71", "B-29"])
        self.assertEqual(view["working"], self.view["working"])
        self.use(cowork.land, dict(id=run["id"], observed=view))
        observed = self.use(cowork.resume, dict(inquiry=self.uid))
        self.assertEqual(observed["view"], view)

    def test_all_and_marks_do_not_carry_a_previous_subset(self):
        run, _ = self.follow("列出全部回价。", part=None, codes=["B-29", "A-71"])
        self.assertIn("C-03", str(run["result"]["cards"]))
        self.assertFalse(run["result"]["view"]["layout"].get("members"))
        self.assertEqual(run["result"]["view"]["working"]["sale"], "903.36")

    def test_off_page_and_unrelated_parts_cannot_authorize_the_group(self):
        for args in (
            dict(tab="summary"),
            dict(part="Q1"),
            dict(part="Q8"),
            dict(question="列出全部回价。"),
            dict(question="比较丙的成本。"),
        ):
            r, core = self.follow(**args)
            if "tab" in args:
                self.assertNotIn("displayed", json.loads(core.last))
                self.assertNotIn("displayed_part", core.schema["properties"])
            self.assertEqual(r["state"], "failed")
            self.assertNotIn("result", r)
        self.assertEqual(self.use(cowork.resume, dict(inquiry=self.uid))["view"], self.view)

    def test_layout_and_buyer_in_separate_parts(self):
        req = dict(
            inquiry=self.uid,
            intent="plan",
            key=uuid4().hex,
            tab="compare",
            question="售价不要动。这里的两家分别要几天，负责核价的是谁？",
            revision=self.state["revision"],
            basis=self.state["basis"],
        )
        pk = self.use(assistance.start, req)["id"]
        data = proposal(
            [("", ["keep_draft"]), ("", ["arrange"]), ("", ["owner"])],
            codes=[],
            displayed_part="Q2",
            columns=["code", "supplier", "days", "checked_by"],
            sort="days",
        )
        self.assertTrue(assistance.work_once(Observe(data)))
        job = self.use(assistance.progress, dict(id=pk))
        self.assertEqual(job["state"], "ready")
        r = job["result"]
        self.assertFalse(r["unanswered"])
        self.assertEqual(r["view"]["layout"]["members"], ["B-29", "A-71"])
        self.assertEqual(r["view"]["working"], self.view["working"])
        times = str([c["lines"] for c in r["cards"] if "几天" in c["part"]])
        owners = str([c["lines"] for c in r["cards"] if "谁" in c["part"]])
        for s in ("2 天", "4 天", "B-29", "A-71"):
            self.assertIn(s, times)
        for s in ("核价经办人", "B-29", "A-71"):
            self.assertIn(s, owners)
        self.assertNotIn("C-03", str(r))
        self.assertEqual(Receipt.objects.count(), self.before)
