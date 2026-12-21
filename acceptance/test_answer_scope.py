# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""J01. A claim about a rate, its proof and a client restriction have different sources."""

from hashlib import sha256

from playwright.sync_api import expect

from core.models import Receipt, Run
from dev.journey import checkpoint
from dev.scenario import FIXTURES
from runtime.assistance import work_once
from .browser import Browser
from .doubles import Reply


class AnswerScope(Browser):
    def ask(self, stage, role, parts, tab, **options):
        self.db(lambda: checkpoint(self.people, stage))
        before = self.db(Receipt.objects.count)
        self.login(role)
        p = self.p
        p.locator(".record").filter(has_text="LC-184").click()
        self.button("询价助手")
        p.get_by_label("交代工作").fill("".join(text for text, _ in parts))
        self.button("提问")
        turn = p.locator(".turn").last
        expect(turn).to_have_attribute("data-state", "queued")
        reply = Reply(
            {
                "goals": [{"part": part, "tasks": tasks} for part, tasks in parts],
                "tab": tab,
                **options,
            }
        )
        self.assertTrue(self.db(lambda: work_once(reply)))
        expect(turn).to_contain_text("页面已核对")
        result = self.db(lambda: Run.objects.get().result)
        self.assertEqual(reply.calls, 1)
        self.assertEqual(self.db(Receipt.objects.count), before)
        return turn, result

    def test_contradictory_scope_preserves_answers_and_identifies_the_gap(self):
        question = "改重后两家的采购成本和预计毛利有何变化？"
        other = "以前的版本还能用吗？"
        turn, result = self.ask(
            "revised",
            "lin",
            [(question, ["changes", "compare", "unsupported"]), (other, ["changes"])],
            "drafts",
        )
        text = turn.inner_text()
        for word in (
            question,
            other,
            "历史不可沿用",
            "当前有效",
            "235.50",
            "162.00",
            "632.50",
            "706.00",
        ):
            self.assertIn(word, text)
        self.assertNotIn("此项尚未核实", text)
        self.assertIn(question, str(result["unanswered"]))
        self.assertEqual(text.count("305.50"), 1)
        self.assertEqual(text.count("240.40"), 1)
        self.shot("answer-scope")

    def test_a_distinct_unsupported_request_cannot_vanish(self):
        parts = [("谁负责对客？", ["owner"]), ("帮我订舱。", ["unsupported"])]
        turn, result = self.ask("drafts", "lin", parts, "summary")
        expect(turn).to_contain_text("对客由 林悦 负责")
        expect(turn.locator("section").filter(has_text="帮我订舱")).to_contain_text("尚未核实")
        self.assertIsNone(result["view"]["working"])

    def test_ambiguous_edit_protects_the_empty_desk(self):
        part = "按 940 预填 B-29 并办理其他事项。"
        turn, result = self.ask(
            "drafts",
            "lin",
            [(part, ["unsupported", "prefill"])],
            "compare",
            sale="940",
            prefill_code="B-29",
        )
        self.assertIsNone(result["view"]["working"])
        self.assertIn(part, str(result["unanswered"]))
        expect(turn).not_to_contain_text("编辑中")

    def test_follow_the_three_sources_from_the_same_turn(self):
        parts = [("补证后谁符合要求？", ["source", "compare"]), ("成本多少？", ["compare"])]
        turn, result = self.ask("proven", "zhou", parts, "compare")
        self.assertFalse(result["unanswered"])
        self.assertEqual(turn.inner_text().count("706.00"), 1)
        self.shot("answer-proof-links")
        for label, filename in (
            ("客户中转要求", "11-restriction.eml"),
            ("B-29 供应商回价", "08-rate-B.eml"),
            ("B-29 供应商补证", "12-B-evidence.eml"),
        ):
            with self.subTest(label=label):
                turn.get_by_role("button", name=label, exact=True).click()
                expect(self.p.locator(".doc-nav .chosen")).to_contain_text(filename)
                with self.p.expect_download() as download:
                    self.p.get_by_text("下载原始邮件", exact=True).click()
                self.assertEqual(
                    sha256(download.value.path().read_bytes()).digest(),
                    sha256((FIXTURES / filename).read_bytes()).digest(),
                )
        self.shot("answer-proof-document")

    def test_no_supplier_sources_for_operations(self):
        turn, result = self.ask("proven", "tang", [("查看比选和依据", ["compare", "source"])], "summary")
        expect(turn).to_contain_text("权限")
        for forbidden in ("A-71", "B-29", "706.00", "08-rate-B", "12-B-evidence"):
            self.assertNotIn(forbidden, turn.inner_text() + str(result))

    def test_opening_a_draft_again_uses_the_page_actually_requested(self):
        turn, _ = self.ask("revised", "lin", [("打开内部草稿", ["open"])], "drafts")
        expect(self.p.locator(".tabs .active")).to_have_text("内部草稿")
        self.button("询价概览")
        expect(self.p.locator(".tabs .active")).to_have_text("询价概览")
        turn.get_by_role("button", name="看草稿", exact=True).click()
        expect(self.p.locator(".tabs .active")).to_have_text("内部草稿")
        expect(self.p.locator(".draft-row")).to_have_count(4)
