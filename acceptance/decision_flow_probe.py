# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Inspect what an operator can read without opening technical details."""

from django.test import override_settings
from playwright.sync_api import expect

from dev.returned import returned
from modules.inquiry.models import Inquiry
from modules.procurement.models import RateCheck, Selection
from .test_resume_web import TwoDesks
from .browser import Browser
from . import three_desk_probe as journey


@override_settings(GX_MR_RATES=True)
class DecisionPages(Browser):
    prepare = journey.ThreeDesks.prepare
    first = journey.ThreeDesks.first
    intake_action = journey.ThreeDesks.intake_action
    ask = journey.ThreeDesks.ask

    def read_preview(self, p, *expected):
        box = p.locator("dialog")
        visible = box.inner_text()
        for term in expected:
            self.assertIn(term, visible)
        self.assertNotRegex(visible, r"[a-f0-9]{64}|[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-")
        self.assertNotIn("SHA-256", visible)
        box.get_by_text("查看原件标识与版本", exact=True).click()
        self.assertRegex(box.inner_text(), r"[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-")
        self.button("确认办理", p)
        expect(box).not_to_be_visible()

    def test_decide_from_client_terms_and_supplier_prices(self):
        self.db(self.prepare)
        self.duty = self.new_page()
        self.login("su", self.duty)
        uid = self.first()
        self.login("lin")
        p = self.p
        p.locator(".in-ticket").filter(has_text="LC-184").click()
        expect(p.locator(".in-next")).to_contain_text("直达优先")
        self.shot("10-receive")
        self.intake_action(p, "接手", "我负责跟进客户")
        p.get_by_role("link", name="打开询价", exact=True).click()
        expect(p.locator(".case-step")).to_contain_text("客户身份和付款方")
        expect(p.locator(".case-step")).to_contain_text("付款条件另核")
        self.shot("11-client")
        self.assertNotRegex(p.locator("#work").inner_text(), r"[a-f0-9]{64}")
        self.button("核实客户与付款方")
        expect(p.locator("dialog")).to_contain_text("付款条件待核")
        self.shot("12-payer")
        self.read_preview(p, "LC-184", "岚川纸品", "何澄", "A-017", "付款条件待核")
        self.button("核实客户原话")
        self.shot("13-routing")
        p.locator("[name=d_preference]").select_option("accept")
        p.locator("[name=transfer_policy]").select_option("prefer_direct")
        p.locator("dialog [name=reason]").fill("按客户原话，未同意中转")
        self.button("预览变化")
        expect(p.locator("dialog")).to_contain_text("中转仅作备选")
        self.shot("14-accept")
        self.read_preview(p, "LC-184", "直达优先", "中转仅作备选")
        self.ask()
        buyer = self.new_page(390, 844)
        self.login("zhou", buyer)
        buyer.get_by_role("link", name="LC-184 · 待我接手核价").click()
        summary = buyer.locator(".handoff")
        expect(summary).to_contain_text("林悦")
        expect(summary).to_contain_text("125 kg")
        self.shot("15-ask", buyer)
        self.button("接手核价", buyer)
        buyer.locator("dialog input[name=reason]").fill("按本票要求核价")
        self.confirm(buyer)
        expect(summary).to_contain_text("已核 0/2")
        self.shot("16-source", buyer)
        self.button("关联 A-71", buyer)
        self.confirm(buyer)
        self.assertFalse(self.db(lambda: RateCheck.objects.filter(inquiry=uid).exists()))
        self.button("核对 A-71", buyer)
        self.button("确认核价", buyer)
        buyer.locator("dialog input[name=reason]").fill("按原件计费及一次安检费")
        self.button("预览变化", buyer)
        expect(buyer.locator("dialog")).to_contain_text("这份核价")
        self.shot("17-rate", buyer)
        self.read_preview(buyer, "A-71", "562.50", "217", "安检费", "中转")
        expect(summary).to_contain_text("已核 1/2")
        expect(summary.get_by_role("button", name="交回核价结果")).to_have_count(0)
        self.assertEqual(self.db(lambda: Inquiry.objects.get(pk=uid).owner.name), "林悦")


@override_settings(GX_MR_RATES=True)
class DecisionResults(TwoDesks):
    def test_change_takes_priority_over_yesterdays_prices(self):
        self.uid = self.db(lambda: returned(self.people))
        self.start()
        self.db(lambda: journey.Inbox().deliver("12:21", "更正 LC-184", "仅 LC-184 毛重更正为 251 kg。"))
        expect(self.p.locator("[data-next]")).to_contain_text("251 kg", timeout=9000)
        self.shot("18-review-weight")
        expect(self.p.locator("h1")).to_contain_text("是否采信")
        expect(self.p.get_by_role("link", name="核对待办补件")).to_be_in_viewport()
        expect(self.p.locator(".decision-main")).not_to_contain_text("0 份有效核价")
        self.assertEqual(self.db(lambda: Inquiry.objects.get(pk=self.uid).gross_kg), 245)
        self.review.reload()
        expect(self.review.locator("h1")).to_contain_text("待核")
        self.assertNotIn("251 kg", self.review.locator("body").inner_text())

    def test_receiving_the_draft_and_actually_choosing_it_are_separate(self):
        self.uid = self.db(lambda: returned(self.people))
        self.start()
        expect(self.p.locator("h1")).to_contain_text("确定内部售价")
        self.shot("19-price")
        self.save("B-29", "乙", "895")
        self.shot("20-saved")
        self.send("乙")
        offer = self.review.locator(".handoff-lead")
        self.shot("21-offer", self.review)
        expect(offer).to_contain_text("接手不会选用")
        self.accept()
        self.shot("22-evaluate", self.review)
        expect(offer).to_contain_text("退回")
        self.button("预览选用乙第 2 版", self.review)
        confirm = self.review.locator("dialog")
        expect(confirm).to_contain_text("189.00")
        self.shot("23-scope", self.review)
        for word in ("直达", "舱位", "林悦", "不会联系客户"):
            self.assertIn(word, confirm.inner_text())
        self.assertFalse(self.db(lambda: Selection.objects.exists()))
        self.button("确认内部选用", self.review)
        expect(self.p.locator("h1")).to_contain_text("已选用乙第 2 版", timeout=9000)
        self.shot("24-result")
        expect(self.p.locator(".handoff-lead")).to_contain_text("尚未回复客户")
        self.assertEqual(self.db(lambda: Selection.objects.count()), 1)
