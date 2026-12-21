# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Round trip the user's exact clauses through queue, tool contract and visible answer."""

import json

from django.test import TestCase
from playwright.sync_api import expect

from core.models import Receipt
from runtime import assistance

from . import test_cowork
from .browser import Browser
from .doubles import Reply


class References(TestCase):
    setUp = test_cowork.Collaboration.setUp
    use = test_cowork.Collaboration.use
    ask = test_cowork.Collaboration.ask

    def test_prompt_and_cards_bind_each_original_clause(self):
        text = "核对改价前后的预计毛利，谁接着管？先不办理。"
        plan = {"goals": [
            {"part": "Q1", "tasks": ["changes"]},
            {"part": "Q2", "tasks": ["owner"]},
            {"part": "Q3", "tasks": ["no_execution"]},
        ]}
        job, core = self.ask(plan, text)
        data = json.loads(core.last)
        self.assertEqual(data["question"], text)
        self.assertEqual(data["parts"], {
            "Q1": "核对改价前后的预计毛利，", "Q2": "谁接着管？", "Q3": "先不办理。",
        })
        self.assertEqual(job["state"], "ready")
        result = job["result"]
        self.assertFalse(result["unanswered"])
        self.assertEqual("".join(c["part"] for c in result["cards"]), text)
        self.assertIn("未选用", str(result["cards"]))
        self.assertIn("林悦", str(result["cards"]))
        self.assertEqual(Receipt.objects.count(), self.before)

    def test_references_allow_only_a_separately_grounded_filter_and_edit(self):
        question = "把表格按时效排，只列能核价的行，突出 B-29，按 935.70 美元预填。"
        goals = [
            {"part": "Q1", "tasks": ["arrange"]},
            {"part": "Q2", "tasks": ["arrange", "compare"]},
            {"part": "Q3", "tasks": ["arrange"]},
            {"part": "Q4", "tasks": ["prefill"]},
        ]
        plan = {
            "tab": "compare", "sort": "days", "goals": goals, "codes": ["B-29"],
            "prefill_code": "B-29", "sale": "935.70",
            "row_filter": {"only": "eligible", "instruction": "只列能核价的行"},
        }
        job, _ = self.ask(plan, question)
        self.assertEqual(job["state"], "ready")
        result = job["result"]
        self.assertFalse(result["unanswered"])
        self.assertEqual(result["view"]["working"]["sale"], "935.70")
        self.assertEqual(result["view"]["layout"]["scope"], "eligible")
        self.assertNotIn("C-03", str(result["references"]))
        for field, value in [("sale", "4"), ("row_filter", {"only": "eligible", "instruction": "Q2"})]:
            rejected, _ = self.ask(plan | {field: value}, question, field)
            self.assertEqual(rejected["state"], "failed")
            self.assertNotIn("result", rejected)
        self.assertEqual(Receipt.objects.count(), self.before)

    def test_question_ids_do_not_grant_procurement_edit_access(self):
        plan = {
            "goals": [{"part": "Q1", "tasks": ["compare"]}, {"part": "Q2", "tasks": ["prefill"]}],
            "prefill_code": "A-71", "sale": "875",
        }
        job, _ = self.ask(plan, "列出全部，按 875 美元预填 A-71", who="zhou")
        self.assertEqual(job["state"], "ready")
        self.assertIsNone(job["result"]["view"]["working"])
        self.assertTrue(job["result"]["unanswered"])
        self.assertEqual(Receipt.objects.count(), self.before)

    def test_no_approximate_repair_of_business_terms(self):
        job, _ = self.ask(
            {"goals": [{"part": "请核实计费重量", "tasks": ["changes"]}]},
            "请核实计费金额",
        )
        self.assertEqual(job["state"], "failed")
        self.assertNotIn("result", job)
        self.assertEqual(Receipt.objects.count(), self.before)

    def test_duplicate_out_of_order_unknown_or_mixed_references_do_not_land(self):
        for i, parts in enumerate([("Q1", "Q1"), ("Q2", "Q1"), ("Q1", "Q3"), ("Q1", "谁跟进")]):
            with self.subTest(sequence=parts):
                job, _ = self.ask(
                    {"goals": [{"part": p, "tasks": ["owner"]} for p in parts]},
                    "谁接手，谁跟进", "mismatch-" + str(i),
                )
                self.assertEqual(job["state"], "failed")
                self.assertNotIn("result", job)
        self.assertEqual(Receipt.objects.count(), self.before)

    def test_omitted_repeated_clause_remains_visible_and_halts_prefill(self):
        job, _ = self.ask(
            {
                "goals": [
                    {"part": "Q1", "tasks": ["owner"]},
                    {"part": "Q3", "tasks": ["prefill"]},
                ],
                "prefill_code": "B-29", "sale": "913.70",
            },
            "谁负责，谁负责？给 B-29 先填 913.70",
        )
        self.assertEqual(job["state"], "ready")
        self.assertIn("谁负责", str(job["result"]["unanswered"]))
        self.assertIsNone(job["result"]["view"]["working"])
        self.assertEqual(Receipt.objects.count(), self.before)

    def test_inline_numbers_and_long_requests_are_lossless(self):
        for i, text in enumerate([
            "这票共 1,200.50 kg，谁负责？",
            "请跟进！！  现在谁负责？\n问客户了吗？",
            "，".join(["负责人"] * 14),
        ]):
            job, core = self.ask({"goals": [{"part": "Q1", "tasks": ["owner"]}]}, text, f"q{i}")
            parts = json.loads(core.last)["parts"]
            self.assertEqual("".join(parts.values()), text)
            self.assertLessEqual(len(parts), 12)
            self.assertEqual(job["state"], "ready")
            if not i:
                self.assertEqual(parts["Q1"], "这票共 1,200.50 kg，")
            self.assertEqual(Receipt.objects.count(), self.before)


class ReferencedComparison(Browser):
    def test_every_condition_and_instruction_has_a_visible_source(self):
        from dev.journey import drafted

        self.db(lambda: drafted(self.people))
        self.login("zhou")
        self.p.locator(".record").filter(has_text="LC-184").click()
        self.button("询价助手")
        question = "有补充材料。核实每份回价，谁负责？先不选用。"
        before = self.db(Receipt.objects.count)
        self.p.get_by_label("交代工作").fill(question)
        self.button("提问")
        turn = self.p.locator(".turn").last
        expect(turn).to_have_attribute("data-state", "queued")
        agent = Reply({"goals": [
            {"part": "Q1", "tasks": ["compare"]},
            {"part": "Q2", "tasks": ["compare", "arrange"]},
            {"part": "Q3", "tasks": ["owner"]},
            {"part": "Q4", "tasks": ["no_execution"]},
        ], "tab": "compare", "row_filter": "all"})
        self.assertTrue(self.db(lambda: assistance.work_once(agent)))
        expect(turn).to_have_attribute("data-state", "ready")
        expect(turn).to_contain_text("页面已核对")
        for text in ("有补充材料", "核实每份回价", "A-71", "B-29", "C-03", "林悦", "未选用"):
            expect(turn.locator("section").filter(has_text=text).first).to_be_visible()
        expect(turn).not_to_contain_text("尚未核实")
        self.assertEqual(self.db(Receipt.objects.count), before)
        self.shot("reference-comparison")
