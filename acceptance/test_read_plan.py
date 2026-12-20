# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Read-only requests may have several goals. A stray draft field is never an instruction."""

from django.test import TestCase
from playwright.sync_api import expect
from core.access import principal
from core.models import Receipt
from dev.journey import drafted, make_drafts, row, review
from dev.scenario import attach, clock, seed
from runtime import assistance, cowork
from .browser import Browser
from .doubles import Reply
from .transfer import hard_limit


class Observe(Reply):
    def propose(self, skill, context):
        self.schema = skill.schema.model_json_schema()
        self.instructions = skill.instructions
        return super().propose(skill, context)


class Roles(TestCase):
    def setUp(self):
        self.people = seed()
        self.uid, _ = drafted(self.people)

    def ask(self, key, who, tasks, text, **extra):
        member = self.people[who]
        before = Receipt.objects.count()
        with principal(member.user) as a:
            desk = cowork.resume(a, {"inquiry": self.uid})
            job = assistance.start(
                a,
                {
                    "inquiry": self.uid,
                    "intent": "plan",
                    "key": key,
                    "tab": "summary",
                    "basis": desk["basis"],
                    "revision": desk["revision"],
                    "question": text,
                },
            )
        core = Observe({"goals": [{"part": text, "tasks": tasks}], "tab": "compare", **extra})
        self.assertTrue(assistance.work_once(core))
        self.assertEqual(core.calls, 1)
        with principal(member.user) as a:
            result = assistance.progress(a, {"id": job["id"]})
        self.assertEqual(Receipt.objects.count(), before)
        return result, core

    def test_roles_and_noisy_price_fields(self):
        for i, value in enumerate(("", 0, "N/A", ["bad"], {"offer": 784}, "112.20", None)):
            with self.subTest(case=i):
                r, core = self.ask(
                    str(i),
                    "zhou",
                    ["compare", "owner"],
                    "哪些能用，谁负责",
                    sale=value,
                    prefill_code="不应出现的方案",
                )
                self.assertEqual(r["state"], "ready")
                for name in ("prefill_code", "sale"):
                    self.assertNotIn(name, core.schema["properties"])
                    self.assertNotIn(name, core.instructions)
                self.assertIsNone(r["result"]["view"]["working"])
                self.assertIn("林悦", str(r))
                self.assertIn("B-29", str(r))
                self.assertNotIn("不应出现", str(r))
                self.assertFalse(r["result"]["unanswered"])

    def test_request_for_an_unauthorized_prefill_is_explicitly_left_open(self):
        r, _ = self.ask(
            "ask",
            "zhou",
            ["owner", "prefill"],
            "销售是谁？预填 B-29，900 美元",
            sale="900",
            prefill_code="B-29",
        )
        self.assertEqual(r["state"], "ready")
        self.assertIn("林悦", str(r["result"]["cards"]))
        self.assertIsNone(r["result"]["view"]["working"])
        self.assertIn("主责销售", str(r["result"]["unanswered"]))

    def test_active_draft_fields_are_strictly_checked(self):
        r, core = self.ask(
            "price", "lin", ["prefill"], "按 896 给 B-29 填一下", sale="ABC", prefill_code="B-29"
        )
        self.assertIn("sale", core.schema["properties"])
        self.assertEqual(r["state"], "failed")
        self.assertIn("预填售价", r["detail"])
        self.assertNotIn("ABC", str(r))
        read, _ = self.ask("pure", "lin", ["owner"], "谁在办", sale="ABC")
        self.assertEqual(read["state"], "ready")
        self.assertIsNone(read["result"]["view"]["working"])
        strict, _ = self.ask("extra", "zhou", ["compare"], "还能用吗", unknown="内部值")
        self.assertEqual(strict["state"], "failed")
        self.assertNotIn("内部值", str(strict))


class ChangedWeight(Browser):
    def test_profit_eligibility_and_ownership_render_together(self):
        def prepare():
            uid, other = drafted(self.people)
            clock("11:30", advance=True)
            link = attach(self.people["lin"], uid, 10)["object"]
            clock("11:40", advance=True)
            review(self.people["lin"], uid, link, ["gross_kg"], {"gross_kg": "245"})
            make_drafts(self.people, uid)
            hard_limit(self.people, uid)
            return other, row(self.people["su"], other)

        other, unchanged = self.db(prepare)
        before = self.db(Receipt.objects.count)
        p = self.p
        self.login("zhou")
        p.locator(".record").filter(has_text="LC-184").click()
        self.button("询价助手")
        parts = [
            ("这票改重以后毛利前后分别是多少，旧的还能照用吗，", "changes"),
            ("谁接着管？", "owner"),
            ("现在全程不能中转，在采购比选核对所有回价，告诉我哪些明确不符，哪些还要补证，", "compare"),
            ("先别选用。", "hold"),
        ]
        p.get_by_label("交代工作").fill("".join(piece for piece, _ in parts))
        self.button("提问")
        turn = p.locator(".turn").last
        expect(turn).to_have_attribute("data-state", "queued")
        model = Observe(
            {
                "goals": [{"part": s, "tasks": [t]} for s, t in parts],
                "tab": "compare",
                "columns": ["code", "issues", "transfer"],
                "sale": "不是金额",
            }
        )
        self.assertTrue(self.db(lambda: assistance.work_once(model)))
        expect(turn).to_have_attribute("data-state", "ready", timeout=3500)
        expect(turn).to_contain_text("页面已核对")
        for item in (
            "305.50",
            "240.40",
            "235.50",
            "162.00",
            "不可沿用",
            "林悦",
            "需要中转",
            "缺少本票本方案全程直飞证明",
            "0 份可核价",
        ):
            expect(turn).to_contain_text(item)
        expect(p.locator(".offer[data-code]")).to_have_count(3)
        expect(p.locator(".writing")).to_have_count(0)
        self.assertEqual(before, self.db(Receipt.objects.count))
        self.assertEqual(unchanged, self.db(lambda: row(self.people["su"], other)))
        self.shot("procurement-questions")
