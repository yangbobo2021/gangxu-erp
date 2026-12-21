# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""A question about eligibility and an explicit restriction can have different answers."""

from django.test import TestCase
from playwright.sync_api import expect

from . import test_answer_scope, test_read_plan
from .browser import Browser


class Qualification(TestCase):
    setUp = test_read_plan.Roles.setUp
    ask = test_read_plan.Roles.ask

    def test_assessment_has_no_implicit_exclusions(self):
        job, core = self.ask("who", "lin", ["compare", "arrange", "owner"], "有哪些方案能接，谁负责")
        field = core.schema["properties"]["row_filter"]
        self.assertEqual(field["default"], "all")
        self.assertNotIn("enum", field)
        self.assertIn("instruction", core.schema["$defs"]["RowRestriction"]["required"])
        result = job["result"]
        self.assertEqual(result["view"]["layout"]["scope"], "all")
        for code in ("A-71", "B-29", "C-03"):
            self.assertIn(code, str(result["cards"]))
            self.assertIn(code, str(result["references"]))

    def test_exclusive_request_limits_both_the_answer_and_its_sources(self):
        question = "只列当前不可用的方案"
        job, _ = self.ask(
            "blocked",
            "zhou",
            ["compare", "arrange"],
            question,
            row_filter={"only": "blocked", "instruction": question, "answer": "visible"},
        )
        self.assertEqual(job["state"], "ready")
        result = job["result"]
        self.assertEqual(result["view"]["layout"]["scope"], "blocked")
        for items in ("cards", "references"):
            self.assertIn("C-03", str(result[items]))
            for hidden in ("A-71", "B-29"):
                self.assertNotIn(hidden, str(result[items]))

    def test_filter_cannot_quote_another_request(self):
        job, _ = self.ask(
            "fabricated",
            "lin",
            ["compare", "arrange"],
            "请逐份核对资格",
            row_filter={"only": "eligible", "instruction": "只看合格的"},
        )
        self.assertEqual(job["state"], "failed")
        self.assertIn("未采纳", job["detail"])
        self.assertNotIn("result", job)


class IndependentScopes(Browser):
    ask = test_answer_scope.AnswerScope.ask

    def test_explain_every_offer_but_restrict_the_table(self):
        clause = "表中仅保留能核价的行"
        turn, result = self.ask(
            "drafts",
            "lin",
            [("逐家解释是否可用。", ["compare"]), (clause, ["arrange"])],
            "compare",
            row_filter={"only": "eligible", "instruction": clause, "answer": "all"},
        )
        expect(turn).to_contain_text("C-03")
        expect(turn).to_contain_text("比选显示 2 份")
        expect(self.p.locator(".offer[data-code]")).to_have_count(2)
        expect(self.p.locator(".offer[data-code=C-03]")).to_have_count(0)
        self.assertIn("C-03 供应商回价", str(result["references"]))
        self.assertIsNone(result["view"]["working"])
        self.shot("qualification-table")
