# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Only the product UI drives the handoff. Check effects in PostgreSQL separately."""

from django.test import override_settings
from playwright.sync_api import expect

from core.models import Event, Job, Receipt
from dev.returned import returned
from dev.scenario import clock
from modules.inquiry.models import Demand, Inquiry
from modules.pricing.models import Draft
from modules.procurement.models import Selection
from .browser import Browser


@override_settings(GX_MR_RATES=True)
class DecisionHandoff(Browser):
    def setUp(self):
        super().setUp()
        self.uid = self.db(lambda: returned(self.people))
        self.before = self.db(self.unchanged)
        self.login("lin")
        self.review = self.new_page(390, 844)
        self.login("zhou", self.review)

    def unchanged(self):
        return (
            Inquiry.objects.values().get(pk=self.uid),
            Demand.objects.values().get(reference="LC-185"),
            list(Draft.objects.filter(sequence=1).order_by("id").values()),
        )

    def save(self, code, label, price):
        self.button("调整 " + code + " 售价")
        self.p.get_by_label("内部售价（USD）").fill(price)
        self.p.get_by_label("保存理由").fill("内部毛利与时效取舍")
        self.button("预览保存")
        self.button("确认保存" + label + "稿")
        expect(self.p.get_by_text("已保存，尚未送选", exact=True)).to_be_visible()

    def send(self, label):
        self.button(f"送选{label}第 2 版")
        expect(self.p.get_by_label("选用人", exact=True)).to_have_value(str(self.people["zhou"].pk))
        self.p.get_by_label("给选用人的说明", exact=True).fill("仅判断这份内部稿，请核对时效")
        self.button("预览送选")
        expect(self.p.locator("dialog")).to_contain_text("周明")
        self.assertEqual(
            self.db(lambda: Job.objects.filter(purpose="draft_review", state="offered").count()), 0
        )
        self.button("确认送选")
        expect(self.p.locator("h1")).to_have_text("等待周明接手")
        expect(self.review.locator("h1")).to_contain_text("林悦请你", timeout=9000)
        expect(self.review.locator(".decision-main")).to_contain_text("请核对时效")

    def accept(self):
        self.button("接手选稿", self.review)
        self.button("确认接手", self.review)
        expect(self.review.locator("h1")).to_contain_text("是否选用")
        expect(self.p.locator("h1")).to_have_text("周明正在选稿", timeout=9000)
        self.assertEqual(
            self.db(lambda: Job.objects.get(purpose="draft_review", state="accepted").owner.name), "周明"
        )

    def test_two_live_sessions_recover_the_same_selection_receipt_after_response_loss(self):
        self.save("B-29", "乙", "888.88")
        expect(self.review.locator("h1")).to_contain_text("核价已交回")
        self.send("乙")
        self.shot("sent-waiting")
        self.shot("buyer-offer", self.review)
        self.button("核价依据", self.review)
        expect(self.review.locator("dialog")).to_contain_text("706.00")
        self.button("关闭", self.review)
        self.accept()
        self.shot("buyer-accepted", self.review)
        self.button("预览选用乙第 2 版", self.review)
        expect(self.review.locator("dialog")).to_contain_text("182.88")
        self.review.get_by_label("选用理由").fill("采用已核时效，不承诺直飞")
        self.button("重新预览选用", self.review)
        expect(self.review.get_by_label("选用理由")).to_have_value("采用已核时效，不承诺直飞")
        self.shot("choose-preview", self.review)

        def drop_response(route):
            self.assertTrue(route.fetch().ok)
            route.abort()

        self.review.route("**/api/actions/buy.select/commit", drop_response, times=1)
        self.button("确认内部选用", self.review)
        expect(self.review.locator("dialog")).to_contain_text("原请求")
        self.button("核实原请求", self.review)
        for p in (self.review, self.p):
            expect(p.locator("h1")).to_contain_text("已选用乙第 2 版", timeout=9000)
            expect(p.locator(".decision-main")).to_contain_text("尚未回复客户")
        self.shot("result-seller")
        self.shot("result-buyer", self.review)
        receipt = self.db(lambda: Receipt.objects.get(action="buy.select"))
        for p in (self.p, self.review):
            p.reload()
            self.button("查看选用回执", p)
            expect(p.locator("dialog")).to_contain_text(str(receipt.id))
            expect(p.locator("dialog")).to_contain_text("内部毛利与时效取舍")
            expect(p.locator("dialog")).to_contain_text("采用已核时效，不承诺直飞")
            self.button("关闭", p)
            p.goto(self.live_server_url + "/inquiries/" + self.uid + "#history")
            log = p.get_by_role("region", name="内部送选履历")
            expect(log).to_contain_text("B-29 第 2 版")
            expect(log).to_contain_text("林悦 · 指定送选")
            expect(log).to_contain_text("周明 · 接手选稿")
            expect(log).to_contain_text("采用已核时效，不承诺直飞")
            expect(log).to_contain_text(str(receipt.id))
            self.shot("history-" + str(p.viewport_size["width"]), p)
            log.get_by_role("link", name="查看选用记录").click()
            expect(p.locator("h1")).to_contain_text("已选用乙第 2 版")

        def evidence():
            self.assertEqual(Selection.objects.get().facts["code"], "B-29")
            self.assertEqual(Draft.objects.get(picked_at__isnull=False).snapshot["sale"], "888.88")
            self.assertEqual(
                list(
                    Event.objects.filter(receipt=receipt).order_by("pk").values_list("kind", flat=True)
                ),
                ["selection", "draft", "draft_review"],
            )
            self.assertEqual(Job.objects.get(purpose="draft_review").state, "done")
            return self.unchanged()

        self.assertEqual(self.before, self.db(evidence))

    def test_return_with_evidence_request_and_resubmit(self):
        self.save("A-71", "甲", "854.41")
        self.send("甲")
        self.accept()
        self.button("退回补充", self.review)
        self.review.get_by_label("退回原因").fill("请先确认客户是否接受中转，补充航线证明")
        self.button("预览退回", self.review)
        self.button("确认退回", self.review)
        expect(self.p.locator(".decision-main")).to_contain_text("补充航线证明", timeout=9000)
        self.shot("returned-to-seller")
        self.assertEqual(self.before, self.db(self.unchanged))
        self.assertFalse(
            self.db(
                lambda: (
                    Selection.objects.exists() or Draft.objects.filter(picked_at__isnull=False).exists()
                )
            )
        )
        self.assertEqual(self.db(lambda: Job.objects.get(purpose="draft_review").owner.name), "林悦")
        self.button("继续调整")
        self.save("B-29", "乙", "903")
        self.send("乙")
        self.button("拒绝接手", self.review)
        self.review.get_by_label("拒接原因").fill("无法在期限前核实")
        self.button("预览拒接", self.review)
        self.button("确认拒接", self.review)
        expect(self.p.locator(".decision-main")).to_contain_text("无法在期限前核实", timeout=9000)
        self.assertEqual(
            self.db(lambda: Job.objects.filter(purpose="draft_review", state="returned").count()), 2
        )
        self.button("查看交接记录")
        expect(self.p.locator("dialog")).to_contain_text("补充航线证明")
        expect(self.p.locator("dialog")).to_contain_text("无法在期限前核实")
        self.assertEqual(self.before, self.db(self.unchanged))

    def test_standard_views_cannot_approve_or_switch_drafts(self):
        self.review.goto(self.live_server_url + "/inquiries/" + self.uid + "#compare")
        expect(self.review.get_by_role("link", name="查看核价交回进度")).to_be_visible()
        expect(self.review.get_by_role("link", name="回到指定稿办理")).to_have_count(0)
        self.review.get_by_role("link", name="查看核价交回进度").click()
        expect(self.review.locator("h1")).to_contain_text("核价已交回")
        self.save("B-29", "乙", "881")
        self.send("乙")
        self.accept()
        for view, label in (("compare", "选用方案"), ("drafts", "选用此稿")):
            self.review.goto(self.live_server_url + "/inquiries/" + self.uid + "#" + view)
            expect(self.review.get_by_role("link", name="回到指定稿办理").first).to_be_visible()
            expect(self.review.get_by_role("button", name=label, exact=True)).to_have_count(0)
            self.review.get_by_role("link", name="回到指定稿办理").first.click()
            expect(self.review.locator("h1")).to_contain_text("是否选用乙第 2 版")
        self.button("收回送选")
        self.p.get_by_label("收回原因").fill("销售需调整策略")
        self.button("预览收回")
        self.button("确认收回")
        expect(self.review.locator(".decision-main")).to_contain_text("销售需调整策略", timeout=9000)
        self.assertFalse(self.db(lambda: Selection.objects.exists()))

    def test_refusal_does_not_look_like_success_and_preserves_the_other_edit(self):
        self.save("A-71", "甲", "852")
        phone = self.new_page(375, 812)
        self.login("lin", phone)
        self.button("继续调整")
        self.button("调整 B-29 售价")
        self.p.get_by_label("内部售价（USD）").fill("897.65")
        self.button("预览保存")
        expect(self.p.locator("dialog")).to_contain_text("897.65")
        phone.reload()
        expect(phone.get_by_label("内部售价（USD）")).to_have_value("897.65")
        phone.get_by_label("内部售价（USD）").fill("904.21")
        expect(phone.locator("[data-synced]")).to_contain_text("本人编辑已同步")
        self.button("确认保存乙稿")
        expect(self.p.locator("dialog")).to_contain_text("本次未保存")
        expect(self.p.locator("#notice")).to_be_empty()
        expect(self.p.locator("[data-synced]")).not_to_contain_text("本人编辑已同步")
        expect(self.p.locator("dialog")).to_contain_text("904.21")
        expect(self.p.locator("dialog")).to_contain_text("897.65")
        self.shot("clear-refusal")
        self.button("使用最新内容")
        expect(self.p.get_by_label("内部售价（USD）")).to_have_value("904.21")
        self.assertEqual(self.db(lambda: Draft.objects.count()), 3)
        self.assertFalse(self.db(lambda: Job.objects.filter(purpose="draft_review").exists()))

    def test_weight_history_shows_clarification_without_leaving_the_decision(self):
        for page in (self.p, self.review):
            self.button("改重原文", page)
            panel = page.get_by_role("dialog")
            for line in (
                "本次核定 · 245 kg",
                "此前核定 · 125 kg",
                "客户运输要求",
                "2026-12-29 09:00",
                "120 kg",
                "直达优先",
            ):
                expect(panel).to_contain_text(line)
            expect(panel).not_to_contain_text("6 箱印刷品")
            self.assertEqual(panel.get_by_role("link", name="下载邮件原件").count(), 3)
            panel.get_by_text("weights.txt · 核对附件").click()
            expect(panel.get_by_text("TOTAL: 125 kg")).to_be_visible()
            self.shot("weight-proof-" + str(page.viewport_size["width"]), page)
            self.button("关闭", page)
            expect(page.locator("h1")).to_be_visible()

    def test_open_desktop_preserves_input_but_no_longer_claims_unsent_after_phone_handoff(self):
        self.button("调整 B-29 售价")
        price = self.p.get_by_label("内部售价（USD）")
        price.fill("917.93")
        expect(self.p.locator("[data-synced]")).to_contain_text("本人编辑已同步")
        phone = self.new_page(390, 844)
        self.login("lin", phone)
        expect(phone.get_by_label("内部售价（USD）")).to_have_value("917.93")
        self.button("预览保存", phone)
        self.button("确认保存乙稿", phone)
        phone.get_by_role("button", name="送选乙第 2 版").evaluate(
            "el => el.scrollIntoView({block: 'start'})"
        )
        self.button("送选乙第 2 版", phone)
        self.button("预览送选", phone)
        self.button("确认送选", phone)
        expect(phone.locator("h1")).to_have_text("等待周明接手")
        expect(phone.locator("h1")).to_be_in_viewport(ratio=1)
        self.shot("phone-after-confirm", phone)
        expect(self.p.locator("[data-synced]")).to_contain_text("周明待接手", timeout=9000)
        expect(self.p.locator("[data-synced]")).not_to_contain_text("未送选")
        expect(price).to_have_value("917.93")
        expect(price).not_to_be_editable()
        expect(self.p.locator(".decision-status")).to_contain_text("送选待接")
        expect(self.p.locator("h1")).to_contain_text("周明待接手")
        expect(self.p.get_by_role("button", name="预览保存")).to_have_count(0)
        self.db(lambda: clock("12:11", 24, advance=True))
        expect(self.p.locator(".decision-bread")).to_contain_text("12:11", timeout=9000)
        self.shot("desktop-new-progress")
        self.button("查看最新进度")
        expect(self.p.locator("h1")).to_have_text("等待周明接手")
        self.assertEqual(self.before, self.db(self.unchanged))
        self.assertFalse(self.db(lambda: Selection.objects.exists()))

    def test_compare_both_rate_originals_in_one_sheet_and_read_the_entire_mobile_reason(self):
        p = self.review
        self.button("核对已交回内容", p)
        sheet = p.get_by_role("dialog")
        for code in ("A-71", "B-29"):
            entry = sheet.locator("summary").filter(has_text=code)
            expect(entry).to_contain_text("原始回价")
            entry.click()
        expect(sheet.get_by_role("link", name="下载邮件原件")).to_have_count(2)
        expect(sheet.locator("details[open]")).to_have_count(2)
        expect(sheet).to_contain_text("USD 2.50")
        expect(sheet).to_contain_text("USD 2.80")
        self.shot("buyer-originals", p)
        self.button("关闭", p)
        mobile = self.new_page(390, 844)
        self.login("lin", mobile)
        self.button("调整 B-29 售价", mobile)
        why = mobile.get_by_label("保存理由", exact=True)
        text = "仅供内部核价。客户接受中转，仍需核实航班、舱位、货好日期与实际时效。乙稿成本更高，客户更看重运输时效，须在正式对客前再次核实。"
        why.fill(text)
        expect(mobile.locator("[data-synced]")).to_contain_text("已同步")
        expect(why).to_have_value(text)
        self.assertEqual(why.evaluate("x=>x.tagName"), "TEXTAREA")
        self.assertTrue(why.evaluate("x=>x.scrollHeight<=x.clientHeight+1"))
        self.shot("mobile-sales-reason", mobile)
        self.assertEqual(self.before, self.db(self.unchanged))
