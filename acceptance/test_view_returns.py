# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Inspect the actual return button, comparison set and sources after a multi-part request."""

from django.test import TestCase
from playwright.sync_api import expect

from . import test_answer_scope, test_read_plan
from .browser import Browser


class Arrangement(Browser):
    ask = test_answer_scope.AnswerScope.ask

    def check_return(self, tab, title, label, extra):
        clause = "打开" + title
        parts = [("由谁负责？", ["owner"]), (clause, ["arrange", *extra])]
        turn, result = self.ask("revised", "lin", parts, tab)
        expect(self.p.locator(".tabs .active")).to_have_text(title)
        link = turn.locator("section").filter(has_text=clause).get_by_role("button")
        expect(link).to_have_count(1)
        self.assertEqual([c["tab"] for c in result["cards"] if c["part"] == clause], [tab])
        expect(link).to_have_text("看" + label)
        expect(turn).not_to_contain_text("当前没有可用的比选表")
        self.button("询价概览")
        expect(self.p.locator(".tabs .active")).to_have_text("询价概览")
        link.click()
        expect(self.p.locator(".tabs .active")).to_have_text(title)
        self.shot("return-" + tab)

    def test_responsibility_card_opens_the_history(self):
        self.check_return("history", "责任履历", "责任履历", [])

    def test_draft_card_does_not_redirect_to_comparison(self):
        self.check_return("drafts", "内部草稿", "草稿", [])

    def test_two_presentation_tasks_share_one_source_link(self):
        self.check_return("sources", "客户原件", "原件", ["open"])

    def test_query_spanning_several_parts_cannot_authorize_a_filter(self):
        parts = [
            ("请逐家核对全部方案，", ["compare", "arrange"]),
            ("现在谁能用，", ["compare"]),
            ("费用多少？", ["compare"]),
            ("先不选用。", ["no_execution"]),
        ]
        turn, result = self.ask(
            "proven",
            "zhou",
            parts,
            "compare",
            row_filter={"only": "eligible", "instruction": "".join(p for p, _ in parts)},
        )
        self.assertEqual(result["view"]["layout"]["scope"], "all")
        expect(self.p.locator(".offer[data-code]")).to_have_count(3)
        for part in ("A-71", "B-29", "C-03", "706.00", "未选用", "未应用筛选"):
            expect(turn).to_contain_text(part)
        for offer in ("A-71", "B-29", "C-03"):
            self.assertIn(offer, str(result["references"]))
        self.assertIsNone(result["view"]["working"])
        self.shot("all-offers-after-proof")


class FilterBasis(TestCase):
    setUp = test_read_plan.Roles.setUp
    ask = test_read_plan.Roles.ask

    def test_qualification_question_is_not_a_display_restriction(self):
        question = "哪家可核价"
        job, _ = self.ask(
            "all",
            "zhou",
            ["compare"],
            question,
            row_filter={"only": "eligible", "instruction": question},
        )
        self.assertEqual(job["state"], "ready")
        result = job["result"]
        self.assertEqual(result["view"]["layout"]["scope"], "all")
        self.assertIn("未应用筛选", str(result["cards"]))
        self.assertIn("C-03", str(result["references"]))

    def test_explicit_read_only_filter_can_stand_without_a_layout_change(self):
        clause = "仅保留符合要求的回价"
        job, _ = self.ask(
            "rows",
            "zhou",
            ["compare", "owner"],
            f"请{clause}，再说明由谁跟进",
            row_filter={"only": "eligible", "instruction": clause},
        )
        self.assertEqual(job["state"], "ready")
        result = job["result"]
        self.assertEqual(result["view"]["layout"]["scope"], "eligible")
        self.assertIsNone(result["view"]["working"])
        self.assertIn("林悦", str(result["cards"]))
        self.assertNotIn("C-03", str(result["references"]))

    def test_neither_a_question_nor_a_fragment_cut_out_of_a_negation_can_filter(self):
        for index, (text, quote) in enumerate(
            [
                ("哪些可核价，谁负责", "哪些可核价"),
                ("不要只看有资格的，也说明由谁跟进", "只看有资格的"),
            ]
        ):
            job, _ = self.ask(
                f"unsafe-{index}",
                "zhou",
                ["compare", "owner"],
                text,
                row_filter={"only": "eligible", "instruction": quote},
            )
            self.assertEqual(job["state"], "ready")
            result = job["result"]
            self.assertEqual(result["view"]["layout"]["scope"], "all")
            self.assertIn("未应用筛选", str(result["cards"]))
            self.assertIn("C-03", str(result["references"]))

    def test_uncertain_restriction_cannot_enable_an_edit(self):
        question = "核对三家资格。给 B-29 填 889"
        job, _ = self.ask(
            "edit",
            "lin",
            ["arrange", "compare", "prefill"],
            question,
            row_filter={"only": "eligible", "instruction": question},
            prefill_code="B-29",
            sale="889",
        )
        self.assertEqual(job["state"], "ready")
        result = job["result"]
        self.assertIsNone(result["view"]["working"])
        self.assertIn("未预填", str(result["unanswered"]))
