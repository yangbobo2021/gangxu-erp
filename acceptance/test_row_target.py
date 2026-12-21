# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Read-only instructions cannot be used to suppress evidence in a comparison."""

from django.test import TestCase

from . import test_read_plan


class DisplayTargets(TestCase):
    setUp = test_read_plan.Roles.setUp
    ask = test_read_plan.Roles.ask

    def test_inspection_with_no_row_target_never_offers_a_subset(self):
        for index, text in enumerate(
            ("只看不办", "请只看不要操作", "仅看一下", "只显示成本和时效", "只看全部回价", "只看所有方案")
        ):
            with self.subTest(text=text):
                job, model = self.ask(str(index), "lin", ["compare"], text)
                self.assertEqual(job["state"], "ready")
                self.assertEqual(model.schema["properties"]["row_filter"].get("const"), "all")
                self.assertNotIn("row_filter 对象", model.instructions)
                self.assertEqual(job["result"]["view"]["layout"]["scope"], "all")

    def test_proposed_exclusion_needs_a_target_even_on_read_only_comparisons(self):
        for index, text in enumerate(("仅看不要处理", "只看不选用", "只看采购成本", "仅显示所有回价")):
            with self.subTest(text=text):
                job, _ = self.ask(
                    str(index), "zhou", ["compare", "no_execution"], text,
                    row_filter={"only": "eligible", "instruction": text},
                )
                self.assertEqual(job["state"], "ready")
                self.assertEqual(job["result"]["view"]["layout"]["scope"], "all")
                self.assertIn("未应用筛选", str(job["result"]["cards"]))
                for code in ("A-71", "B-29", "C-03"):
                    self.assertIn(code, str(job["result"]["references"]))

    def test_actual_subset_can_be_named_by_its_qualification_and_count(self):
        for index, text in enumerate(("只留能核价的两家", "请仅列可用的回价", "只看可用的")):
            with self.subTest(text=text):
                job, model = self.ask(
                    str(index), "zhou", ["compare"], text,
                    row_filter={"only": "eligible", "instruction": text},
                )
                self.assertNotIn("const", model.schema["properties"]["row_filter"])
                self.assertEqual(job["state"], "ready")
                self.assertEqual(job["result"]["view"]["layout"]["scope"], "eligible")
                self.assertNotIn("C-03", str(job["result"]["references"]))
