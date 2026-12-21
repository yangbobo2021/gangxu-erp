# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""The provider should be able to express fragmentary view instructions without blanks."""

from django.test import TestCase

from . import test_read_plan, test_action_limits


class OfferedContract(TestCase):
    setUp = test_read_plan.Roles.setUp
    ask = test_read_plan.Roles.ask

    def test_each_part_requires_a_nonempty_choice_in_the_offered_schema(self):
        job, core = self.ask("contract", "zhou", ["compare"], "两家相差多少")
        self.assertEqual(job["state"], "ready")
        part = core.schema["$defs"]["Goal"]
        self.assertIn("tasks", part["required"])
        tasks = part["properties"]["tasks"]
        self.assertGreaterEqual(tasks["minItems"], 1)
        self.assertTrue({"arrange", "no_execution", "keep_draft"} <= set(tasks["items"]["enum"]))
        self.assertNotIn("sale", core.schema["properties"])

    def test_arrange_does_not_create_an_edit(self):
        job, _ = self.ask(
            "table",
            "lin",
            ["arrange"],
            "按费用从低到高排，选中 A-71 看明细",
            sort="cost",
            codes=["A-71"],
            row_filter="all",
            sale="700",
        )
        self.assertEqual(job["state"], "ready")
        result = job["result"]
        for text in ("总成本", "A-71", "3 份"):
            self.assertIn(text, str(result["cards"]))
        self.assertIsNone(result["view"]["working"])


class SeveralParts(TestCase):
    setUp = test_action_limits.LimitOnProposal.setUp
    use = test_action_limits.LimitOnProposal.use
    ask = test_action_limits.LimitOnProposal.ask
    submit = test_action_limits.LimitOnProposal.submit

    def test_arrange_and_edit_are_distinct(self):
        job = self.submit(
            [
                {"part": "做个表只含可用的", "tasks": ["arrange"]},
                {"part": "按时效排", "tasks": ["arrange"]},
                {"part": "看 A-71 的条款", "tasks": ["arrange"]},
                {"part": "按 914 美元预填这家", "tasks": ["prefill"]},
                {"part": "别替我下决定", "tasks": ["no_execution"]},
            ],
            sort="days",
            row_filter="eligible",
            codes=["A-71"],
            prefill_code="A-71",
            sale=914,
        )
        self.assertEqual(job["state"], "ready")
        result = job["result"]
        self.assertFalse(result["unanswered"])
        view = result["view"]
        self.assertEqual(view["working"]["sale"], "914.00")
        self.assertEqual(view["working"]["link"], view["link"])
        self.assertEqual(len(result["cards"]), 5)
        for word in ("预计天数", "2 份", "A-71", "未选用"):
            self.assertIn(word, str(result["cards"]))

    def test_one_empty_fragment_identifies_the_problem_without_ignoring_it(self):
        job = self.submit([{"part": "谁在管", "tasks": ["owner"]}, {"part": "另一件事", "tasks": []}])
        self.assertEqual(job["state"], "failed")
        self.assertIn("第 2 段", job["detail"])
        self.assertNotIn("另一件事", job["detail"])
