# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""A view can narrow the rows only when the current user requested a restricted display."""

from django.test import TestCase

from . import test_cowork, test_read_plan


class OfferedRange(TestCase):
    setUp = test_read_plan.Roles.setUp
    ask = test_read_plan.Roles.ask

    def test_assessment_and_cargo_constraints_do_not_offer_a_row_subset(self):
        for index, text in enumerate(("谁符合条件？", "客户只接受直飞", "请不要只列可用方案", "只看成本列")):
            job, core = self.ask(str(index), "zhou", ["compare"], text)
            self.assertEqual(job["state"], "ready")
            self.assertEqual(core.schema["properties"]["row_filter"].get("const"), "all")
            self.assertNotIn("anyOf", core.schema["properties"]["row_filter"])
            self.assertNotIn("RowRestriction", str(core.schema["properties"]))
            self.assertNotIn("sale", core.schema["properties"])
            self.assertNotIn("row_filter 对象", core.instructions)
            self.assertIn("C-03", str(job["result"]["references"]))

    def test_hidden_rows_are_available_to_both_roles_only_with_evidence(self):
        for who in ("zhou", "lin"):
            text = "表中仅保留不能核价的回价"
            job, core = self.ask(
                who, who, ["arrange", "compare"], text,
                row_filter={"only": "blocked", "instruction": text},
            )
            self.assertEqual(job["state"], "ready")
            self.assertNotIn("const", core.schema["properties"]["row_filter"])
            self.assertIn("instruction", core.schema["$defs"]["RowRestriction"]["required"])
            self.assertEqual("sale" in core.schema["properties"], who == "lin")
            self.assertEqual(job["result"]["view"]["layout"]["scope"], "blocked")
            self.assertIn("C-03", str(job["result"]["references"]))
            self.assertNotIn("B-29", str(job["result"]["references"]))

    def test_all_and_question_cannot_be_used_as_positive_exclusion_evidence(self):
        for index, text in enumerate(("逐份比较全部回价", "哪家能用", "只接受直飞", "核实所有备选方案")):
            job, _ = self.ask(
                str(index), "lin", ["compare", "arrange"], text,
                row_filter={"only": "eligible", "instruction": text},
            )
            self.assertEqual(job["state"], "ready")
            result = job["result"]
            self.assertEqual(result["view"]["layout"]["scope"], "all")
            self.assertIn("未应用筛选", str(result["cards"]))
            for code in ("A-71", "B-29", "C-03"):
                self.assertIn(code, str(result["references"]))


class ScopedProposal(TestCase):
    setUp = test_cowork.Collaboration.setUp
    use = test_cowork.Collaboration.use
    ask = test_cowork.Collaboration.ask

    def test_a_quote_must_come_from_the_authorized_display_clause(self):
        text = "解读全部回价，表中只留可用的行。"
        plan = {
            "tab": "compare",
            "goals": [
                {"part": "Q1", "tasks": ["compare", "arrange"]},
                {"part": "Q2", "tasks": ["arrange"]},
            ],
        }
        for index, (quoted, scope) in enumerate(
            (("解读全部回价", "all"), ("表中只留可用的行", "eligible"))
        ):
            rule = {"only": "eligible", "instruction": quoted, "answer": "all"}
            job, _ = self.ask(plan | {"row_filter": rule}, text, str(index))
            self.assertEqual(job["state"], "ready")
            self.assertEqual(job["result"]["view"]["layout"]["scope"], scope)
            self.assertIn("C-03", str(job["result"]["references"]))

    def test_falsely_restricting_the_table_cannot_enable_prefill(self):
        text = "再核实所有回价。预填乙 B-29 为 924 美元"
        job, _ = self.ask({
            "goals": [
                {"part": "Q1", "tasks": ["arrange", "compare"]},
                {"part": "Q2", "tasks": ["prefill"]},
            ],
            "row_filter": {"only": "eligible", "instruction": "再核实所有回价"},
            "sale": "924", "prefill_code": "B-29",
        }, text)
        self.assertEqual(job["state"], "ready")
        self.assertIsNone(job["result"]["view"]["working"])
        self.assertIn("未预填", str(job["result"]["unanswered"]))
