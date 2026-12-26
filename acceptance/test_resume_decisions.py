# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Past results stay readable. The next step follows the live ticket and office clock."""

from datetime import datetime, timedelta
from django.test import override_settings
from playwright.sync_api import expect

from core.models import Job
from dev.journey import row
from dev.returned import letter, read, returned
from dev.scenario import act, clock
from modules.inquiry.models import Demand
from modules.procurement.models import Selection
from runtime import tracking
from . import test_quote_review
from .test_resume_web import TwoDesks


@override_settings(GX_MR_RATES=True)
class DecisionRecovery(TwoDesks):
    def seed_office(self, *, picked=False):
        case = test_quote_review.ReviewFixture()
        case.p = self.people
        case.lin, case.buyer = self.people["lin"], self.people["zhou"]
        case.uid = returned(self.people)
        case.q = row(case.lin, case.uid)
        case.saved = {code: case.save(code, sale) for code, sale in (("A-71", "849"), ("B-29", "899"))}
        case.order = case.saved["A-71"] | dict(to=case.buyer.pk, due_at=clock("12:44", 24).isoformat())
        if picked:
            case.invite()
            case.respond("accept")
            act(case.buyer, "buy.select", case.saved["A-71"] | dict(review=case.pk, review_version=2))
            case.save("A-71", "852")
        return case

    def test_last_minute_slot_then_no_slot_then_due_and_overdue(self):
        case = self.db(self.seed_office)
        deadline = datetime.fromisoformat(case.q["due_at"])

        def advance(seconds):
            instant = deadline + timedelta(seconds=seconds)
            self.db(lambda: clock(instant.strftime("%H:%M:%S"), instant.day, advance=True))

        advance(-61)
        self.login("lin")
        p = self.p
        self.button("送选乙第 2 版")
        field = p.locator("dialog [name=due_at]")
        last = (deadline - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M")
        for key in ("min", "max"):
            expect(field).to_have_attribute(key, last)
        expect(field).to_have_value(last)
        self.button("取消")
        advance(-60)
        expect(p.locator('[data-choice="send"]')).to_have_count(0, timeout=9000)
        expect(p.locator(".decision-main")).to_contain_text("没有可选的交回时间")
        self.shot("resume-no-minute")
        advance(0)
        self.db(lambda: tracking.tick("SHA-A"))
        expect(p.locator(".decision-due")).to_contain_text("已到期", timeout=9000)
        advance(1)
        p.reload()
        expect(p.locator(".decision-due")).to_contain_text("升级")
        expect(p.locator(".decision-main")).to_contain_text("林悦")
        expect(p.locator('[data-choice="send"]')).to_have_count(0)
        self.shot("resume-overdue")
        p.get_by_role("link", name="核对客户回复依据").click()
        expect(p.locator("#work")).to_have_attribute("data-inquiry", case.uid)
        self.assertFalse(self.db(lambda: Job.objects.filter(purpose="draft_review").exists()))
        self.assertEqual(self.db(lambda: row(case.lin, case.uid)), case.q)

    def test_past_choice_and_current_alternative_are_independent(self):
        case = self.db(lambda: self.seed_office(picked=True))
        old = self.db(lambda: Selection.objects.get().facts["draft"])
        self.assertEqual(old, case.saved["A-71"]["draft"])
        self.uid = case.uid
        self.start()
        expect(self.p.locator("h1")).to_contain_text("选用依据已变")
        self.button("查看选用回执")
        expect(self.p.locator("dialog")).to_contain_text("A-71 第 2 版")
        self.button("关闭")
        expect(self.p.get_by_role("button", name="送选乙第 2 版")).to_be_visible()
        self.shot("resume-history-and-valid")
        self.send("乙")
        self.accept()
        self.select("乙")
        self.assertEqual(
            self.db(lambda: Selection.objects.get().facts["draft"]), case.saved["B-29"]["draft"]
        )
        self.button("查看选用回执")
        expect(self.p.locator("dialog")).to_contain_text("此前 · A-71 第 2 版")

    def deliver(self, kg, minute):
        at = clock(minute, 24, advance=True)
        mail = letter("更正 LC-184", f"只改 LC-184，毛重以 {kg} kg 为准。LC-185 不变。", at)
        act(
            self.people["su"],
            "intake.import",
            dict(message=mail, received_at=at.isoformat(), reason="收到更正"),
        )

    def confirm_weight(self, kg):
        p = self.p
        link = p.get_by_role("link", name="核对待办补件")
        expect(link).to_be_visible(timeout=9000)
        link.click()
        p.locator("#in-edit [name=use_gross_kg]").check()
        p.locator("#in-edit [name=gross_kg]").fill(str(kg))
        p.locator("#in-edit [name=reuse]").check()
        p.locator("#in-edit textarea").fill("核实本票更新的毛重")
        self.button("预览关联")
        self.button("确认办理")
        expect(p.locator("#in-receipt")).to_contain_text("回执")
        self.assertEqual(float(self.db(lambda: row(self.people["lin"], self.uid))["gross_kg"]), kg)
        p.goto(self.live_server_url)

    def test_pending_evidence_is_not_an_approved_weight(self):
        self.uid = self.db(lambda: returned(self.people))
        self.start()
        self.db(lambda: self.deliver(256, "12:11"))
        p = self.p
        expect(p.locator(".decision-status")).to_contain_text("0 份当前有效", timeout=9000)
        expect(p.locator(".decision-status")).not_to_contain_text("客户要求已核对")
        expect(p.locator(".decision-main")).to_contain_text("上次核定 245 kg")
        expect(p.locator(".decision-main")).to_contain_text("256 kg")
        expect(p.locator(".decision-main")).to_contain_text("林悦")
        self.assertEqual(self.db(lambda: row(self.people["lin"], self.uid))["gross_kg"], "245.000")
        self.shot("resume-pending")
        self.review.reload()
        expect(self.review.locator(".decision-status")).to_contain_text("待核")
        expect(self.review.locator("body")).not_to_contain_text("256 kg")
        expect(self.review.locator('a[href^="/inbox/"]')).to_have_count(0)
        self.confirm_weight(256)
        expect(p.get_by_role("link", name="重新安排核价")).to_be_visible()
        expect(p.locator("[data-choice=send]")).to_have_count(0)
        self.assertFalse(self.db(lambda: Selection.objects.exists()))

    def test_accepted_then_weight_changes_and_returns_requires_new_handoff(self):
        self.uid = self.db(lambda: returned(self.people))
        neighbor = self.db(lambda: Demand.objects.values().get(reference="LC-185"))
        self.start()
        self.save("B-29", "乙", "891.70")
        self.send("乙")
        self.accept()
        for kg, minute in ((256, "12:11"), (245, "12:12")):
            self.db(lambda: self.deliver(kg, minute))
            self.confirm_weight(kg)
        buyer = self.review
        buyer.reload()
        expect(buyer.locator("h1")).to_contain_text("重新核对")
        expect(buyer.locator("[data-choice=pick]")).to_have_count(0)
        self.button("退回补充", buyer)
        buyer.get_by_label("退回原因").fill("改回原值也须按新补件核价")
        self.button("预览退回", buyer)
        self.button("确认退回", buyer)
        p = self.p
        expect(p.locator(".decision-main")).to_contain_text("改回原值", timeout=9000)
        expect(p.locator("[data-choice=send]")).to_have_count(0)
        p.get_by_role("link", name="重新安排核价").click()
        self.ask_rates()
        buyer.goto(self.compare)
        self.reply("接手核价")
        self.check("A-71")
        self.check("B-29")
        self.reply("交回核价结果")
        buyer.goto(self.live_server_url)
        p.goto(self.live_server_url)
        self.button("继续调整")
        self.save("A-71", "甲", "856.18")
        self.send("甲")
        self.accept()
        self.select("甲")
        self.assertEqual(self.db(lambda: Selection.objects.get().facts["code"]), "A-71")
        self.assertEqual(self.db(lambda: Demand.objects.values().get(reference="LC-185")), neighbor)
        self.assertEqual(self.db(lambda: len(read(self.people["zhou"], "work"))), 0)
