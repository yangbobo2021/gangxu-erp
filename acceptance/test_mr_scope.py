# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""One named rate is independent of model order, permission and editable prices."""

from django.test import TestCase
from . import test_cowork


QUESTION = "只给我看乙方案的成本和谁核过价，按售价 868 美元预填乙稿，先别保存。"
PLAN = {
    "goals": [
        {"part": "Q1", "tasks": ["compare", "owner"]},
        {"part": "Q2", "tasks": ["prefill"]},
        {"part": "Q3", "tasks": ["no_execution"]},
    ],
    "tab": "compare",
    "codes": ["B-29"],
    "prefill_code": "B-29",
    "sale": "868",
}


class NamedRate(TestCase):
    setUp = test_cowork.Collaboration.setUp
    use = test_cowork.Collaboration.use
    ask = test_cowork.Collaboration.ask

    def test_consistent_filter_fields_and_anchor(self):
        for name in ("lin", "zhou"):
            run, model = self.ask(PLAN, QUESTION, name, name)
            result = run["result"]
            self.assertIn("乙", model.last)
            for value in ("627.60", "B-29", "采购核价经办人"):
                self.assertIn(value, str(result["cards"]))
            self.assertNotIn("A-71", str(result))
            self.assertEqual(result["view"]["layout"]["only"], "B-29")
            if name == "lin":
                self.assertEqual(result["view"]["working"]["sale"], "868.00")
                self.assertFalse(result["unanswered"])
            else:
                self.assertIsNone(result["view"]["working"])
                self.assertIn("销售", str(result["unanswered"]))
        no_cost, core = self.ask(PLAN, QUESTION, "x", "su")
        self.assertEqual(no_cost["state"], "failed")
        self.assertNotIn("result", no_cost)
        for hidden in ["627.60", "562.50", "Birch", "B-29"]:
            self.assertNotIn(hidden, str(no_cost) + core.last)

    def test_do_not_use_cost_or_a_different_price(self):
        text = QUESTION.replace("按售价 868 美元", "")
        missing, _ = self.ask(PLAN | dict(sale=None), text)
        self.assertNotIn("627.60", str(missing["result"]["view"]["working"]))
        self.assertIn("售价", str(missing["result"]["unanswered"]))
        for n, question in enumerate(
            (
                QUESTION.replace("乙稿", "甲稿"),
                QUESTION.replace("按售价 868 美元", "不要按售价 868 美元"),
                QUESTION.replace("按售价 868 美元", "按 868 千克的计费重"),
                QUESTION.replace("只给我看", "LC-185 只给我看"),
            )
        ):
            job, _ = self.ask(PLAN, question, "outside" + str(n))
            self.assertFalse(job.get("result", {}).get("view", {}).get("working"), question)
