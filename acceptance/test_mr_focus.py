# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Check what the operator can see independently of the number of answered clauses."""

from django.test import TestCase
from playwright.sync_api import expect
from pydantic import ValidationError

from core.models import Event, Receipt, Run
from runtime import assistance, work_review
from .browser import Browser
from .doubles import Reply
from .test_adopt import rows
from .test_channel import setup
from .test_mr_limits import collect
from .test_mr_runs import answer, api, command


class Focus(TestCase):
    def setUp(self):
        self.su = setup()["su"]
        collect()
        self.item = rows(self.su)[0]

    def ask(self, text, proposal):
        counts = Event.objects.count(), Receipt.objects.count()
        pk = api(self.su, "start", **command(self.item, text))["id"]
        model = Reply(proposal)
        self.assertTrue(assistance.work_once(model))
        state = api(self.su, "progress", id=pk)
        self.assertEqual(model.calls, 1)
        self.assertEqual(counts, (Event.objects.count(), Receipt.objects.count()))
        self.assertFalse(state.get("landing"))
        return state

    def test_separate_choice_required_once_and_only_for_one_letter(self):
        schema = work_review.skill().schema
        self.assertIn("locate", schema.model_json_schema()["required"])
        for invalid in [answer("work"), answer("open"), answer("evidence") | {"locate": "body"}]:
            with self.assertRaises(ValidationError):
                schema.model_validate(invalid)
        for scope in ("overview", "inquiries", "demand"):
            other = work_review.skill(scope, single=False).schema.model_json_schema()
            self.assertNotIn("locate", other["properties"])

    def test_older_general_answer_cannot_claim_success(self):
        state = self.ask("将分歧处展现在我面前。谁负责？", answer("work", "owner"))
        self.assertFalse(state.get("result", {}).get("view"))
        self.assertTrue(state["state"] == "failed" or state["result"]["gaps"])

    def test_combined_request_keeps_summary_and_shows_each_source_once(self):
        result = self.ask("请核对工作概况并圈出差异。", answer("work evidence open") | {"locate": "Q1"})[
            "result"
        ]
        self.assertFalse(result["gaps"])
        self.assertEqual(len(result["view"]["anchors"]), 2)
        self.assertEqual([c["kind"] for c in result["cards"]], ["open", "work"])
        self.assertIn("苏禾", str(result["cards"][1]["lines"]))

    def test_text_only_and_hold_never_trigger_navigation(self):
        for choice, task in (("none", "evidence"), ("stay", "evidence stay")):
            result = self.ask(
                "说一下两边各自的数值。谁在处理？", answer(task, "owner") | {"locate": choice}
            )["result"]
            self.assertFalse(result["gaps"])
            self.assertIsNone(result["view"])
            for text in ("120 kg", "125 kg", "苏禾"):
                self.assertIn(text, str(result["cards"]))

    def test_unknown_basis_and_incompatible_requests_keep_other_answers(self):
        for choice, task in (
            ("Q7", "evidence"),
            ("none", "open"),
            ("Q1", "unsupported"),
            ("Q2", "open"),
        ):
            result = self.ask("看下有差别的地方。谁负责？", answer(task, "owner") | {"locate": choice})[
                "result"
            ]
            self.assertIsNone(result["view"])
            self.assertTrue(result["gaps"])
            self.assertIn("苏禾", str(result["cards"]))

    def test_later_cancellation_and_unverified_condition_win(self):
        for task in ("stay", "stay unsupported", "joint"):
            result = self.ask("看看差别的出处。先等等。", answer("open", task) | {"locate": "Q1"})[
                "result"
            ]
            self.assertIsNone(result["view"])
            self.assertTrue(result["gaps"] or "保留当前页面" in str(result["cards"]))


class ActualFocus(Browser):
    def test_location_from_another_clause_with_a_general_lookup(self):
        self.db(collect)
        self.login("su")
        p = self.p
        p.locator(".in-ticket").click()
        self.button("我的助理")
        p.locator("#work-ask textarea").fill("谁接的？把两份凭据的分歧标出来。别派发。")
        self.button("提问")
        top = p.locator(".turn").first
        expect(top).to_have_attribute("data-state", "queued")
        before = self.db(lambda: (Event.objects.count(), Receipt.objects.count()))
        proposed = answer("owner", "work", "limit") | {"locate": "Q2"}
        self.assertTrue(self.db(lambda: assistance.work_once(Reply(proposed))))
        expect(top).to_have_attribute("data-state", "ready", timeout=6000)
        for line in ("已核对页面", "苏禾", "未登记"):
            expect(top).to_contain_text(line)
        marks = p.locator(".primary-source")
        expect(marks).to_have_count(2)
        expect(marks.first).to_contain_text("120 kg")
        expect(marks.last).to_contain_text("125 kg")
        record = self.db(lambda: Run.objects.get())
        self.assertEqual(record.proposal, proposed)
        self.assertEqual(record.landing["effect"], "view_only")
        self.assertEqual(record.result["gaps"], [])
        self.assertEqual(record.result["cards"][1]["part"], "把两份凭据的分歧标出来。")
        self.assertIn("120 kg", str(record.result["cards"][1]["lines"]))
        self.assertEqual(before, self.db(lambda: (Event.objects.count(), Receipt.objects.count())))
        self.shot("independent-location")
