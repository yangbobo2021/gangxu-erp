# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Compare the feedback seen by two people with the job actually created."""

import re

from django.test import override_settings
from playwright.sync_api import expect

from dev.journey import row
from dev.returned import returned
from . import test_resume_decisions as recovery
from dev.scenario import act, clock
from modules.procurement.models import RateHelp
from runtime import intake
from .browser import Browser
from .test_adopt import edit, manual, pair, rows
from .test_mr_evidence import finish_identity, receive


@override_settings(GX_MR_RATES=True)
class WorkDecisions(Browser):
    def office(self):
        intake.configure("SHA-A", enabled=True, model=False)
        clock("12:10", 24, advance=True)

    def test_duty_reading_the_open_inquiry_sees_the_actual_takeover(self):
        def start():
            self.office()
            intake.collect("SHA-A", pair())
            su, lin = self.people["su"], self.people["lin"]
            return act(su, "intake.confirm", manual(rows(su)[0], lin))["object"]

        uid = self.db(start)
        url = self.live_server_url + "/inquiries/" + uid
        self.login("su")
        self.p.goto(url)
        panel = self.p.locator(".detail-title")
        expect(panel).to_contain_text("待接手")
        expect(panel.get_by_role("button", name="转交整票")).to_be_visible()
        lin = self.new_page(1024, 740)
        self.login("lin", lin)
        lin.goto(url)
        self.button("确认接手", lin)
        lin.get_by_label("办理原因", exact=True).fill("按对客期限跟进")
        self.confirm(lin)
        expect(lin.locator(".case-step")).to_be_visible()
        expect(panel).not_to_contain_text("待接手", timeout=12000)
        expect(panel.get_by_role("button", name="转交整票")).to_have_count(0)
        expect(self.p.locator("#work")).to_contain_text("林悦")
        expect(self.p.locator(".tabs")).not_to_contain_text("采购比选")
        self.assertEqual(self.db(lambda: row(self.people["lin"], uid))["owner"], "林悦")
        self.shot("duty-after-takeover")

    def test_declined_ticket_is_still_in_the_duty_owners_queue(self):
        def declined():
            self.office()
            intake.collect("SHA-A", pair())
            su, lin = self.people["su"], self.people["lin"]
            uid = act(su, "intake.confirm", manual(rows(su)[0], lin))["object"]
            act(lin, "inquiry.decline", edit(row(lin, uid)) | {"reason": "请再核对联系人"})

        self.db(declined)
        p = self.p
        self.login("su")
        ticket = p.locator(".in-ticket").filter(has_text="LC-184")
        expect(ticket).to_contain_text("林悦退回")
        expect(ticket).to_contain_text("回复客户")
        expect(p.locator(".in-next")).to_contain_text("林悦的留言")
        expect(p.locator(".in-next")).to_contain_text("请再核对联系人")
        expect(p.locator(".in-next")).to_contain_text("先核对退回原因")
        self.shot("declined")
        self.button("派发")
        p.locator("dialog select[name=to]").select_option(label="林悦 · 销售")
        p.locator("dialog textarea").fill("联系人已补充核实")
        self.confirm()
        expect(ticket).not_to_contain_text("林悦退回")
        expect(ticket).to_contain_text("等林悦接手")

    def test_transport_decision_and_unconfirmed_terms_are_easy_to_find(self):
        def start():
            self.office()
            intake.collect("SHA-A", pair())
            su, lin = self.people["su"], self.people["lin"]
            uid = act(su, "intake.confirm", manual(rows(su)[0], lin))["object"]
            act(lin, "inquiry.accept", edit(row(lin, uid)))
            return uid

        uid = self.db(start)
        self.login("lin")
        p = self.p
        p.set_viewport_size({"width": 390, "height": 790})
        p.goto(self.live_server_url + "/inquiries/" + uid)
        self.button("客户原件")
        original = p.locator(".doc-grid .original")
        expect(original).to_contain_text("先核实客户与付款方")
        expect(original.get_by_role("button", name="逐项核实")).to_be_visible()
        self.shot("authority-before-entry")
        self.button("先核实客户与付款方")
        self.button("核实客户与付款方")
        dialog = p.locator("dialog")
        expect(dialog).to_contain_text("付款条件")
        expect(dialog).not_to_contain_text("待核项")
        expect(dialog).to_contain_text("付款依据")
        self.shot("payer-and-contact")
        self.button("确认办理")
        card = p.locator(".case-step")
        expect(card).to_contain_text("中转")
        self.shot("decide-requirement")
        card.get_by_role("button", name=re.compile("判断中转要求并核对")).click()
        expect(dialog.locator("[name=transfer_policy]")).to_be_in_viewport()
        expect(dialog.locator("[name=d_preference]")).to_have_value("")
        sent = []
        p.on("request", lambda req: sent.append(req.url))
        self.button("预览变化")
        error = dialog.locator(".transfer-choice [role=alert]")
        expect(error).to_contain_text("请先")
        expect(error).to_be_in_viewport(ratio=1.0)
        expect(dialog.locator("[name=transfer_policy]")).to_be_in_viewport(ratio=1.0)
        expect(dialog.locator("[name=transfer_policy]")).to_be_focused()
        self.assertFalse(any("inquiry.verify/preview" in url for url in sent))
        self.shot("unanswered-condition")
        dialog.get_by_label("中转条件", exact=True).select_option("prefer_direct")
        expect(error).to_have_count(0)
        self.shot("choose-condition")
        expect(dialog).to_contain_text("不代表客户同意中转")
        self.button("采信本组登记值")
        self.button("预览变化")
        expect(dialog).to_contain_text("中转仅作备选")
        expect(dialog).to_contain_text("客户原话")
        expect(dialog.locator("dd", has_text=re.compile("^直达优先$"))).to_have_count(1)
        expect(dialog.get_by_text("拒绝", exact=True)).to_have_count(0)
        for phrase in ("PVG-FRA", "纸质笔记本", "机场到机场", "15", "询价 LC-184"):
            expect(dialog.locator(".adopted")).to_contain_text(phrase)
        self.shot("source-preference")
        self.button("返回修改")
        expect(dialog.locator("[name=transfer_policy]")).to_have_value("prefer_direct")
        self.confirm()
        expect(card).to_contain_text("运输")
        self.assertEqual(
            self.db(lambda: row(self.people["lin"], uid))["transfer_policy"], "prefer_direct"
        )

    def test_same_window_never_carries_a_receipt_to_the_next_role(self):
        def start():
            self.office()
            uid = receive(self.people, pair())
            finish_identity(self.people, uid)
            return uid

        uid = self.db(start)
        self.login("lin")
        p = self.p
        p.goto(self.live_server_url + "/inquiries/" + uid)
        self.button("请同事核价")
        p.locator("select[name=to]").select_option(str(self.people["zhou"].id))
        p.locator("input[name=due_at]").fill("2026-12-24T12:41")
        self.confirm()
        notice = p.locator("#notice")
        expect(notice).to_contain_text("等周明接手")
        expect(p.locator(".case-step")).to_contain_text("12:41")
        expect(p.locator("main")).not_to_contain_text("派发待接")
        expect(p.locator(".case-step")).to_contain_text("首次回复已超时")
        expect(p.locator(".case-step")).not_to_contain_text("仍需在")
        self.shot("wait-for-buyer")
        self.button("退出登录")
        expect(p.locator("#login")).to_be_visible()
        expect(notice).to_be_empty()
        p.get_by_label("账号", exact=True).fill("zhou")
        p.get_by_label("口令", exact=True).fill(self.pins["zhou"])
        self.button("进入港序")
        expect(p.locator(".profile")).to_contain_text("周明")
        expect(notice).to_be_empty()
        p.get_by_role("link", name="LC-184 · 待我接手核价").click()
        expect(p.locator(".rate-decision")).to_contain_text("12:41")
        self.button("接手核价")
        self.confirm()
        expect(notice).to_contain_text("已接手")
        expect(notice).not_to_contain_text("已完成")
        expect(p.locator(".rate-coverage")).to_contain_text("已核 0/2")
        self.button("关联 A-71")
        self.confirm()
        expect(notice).to_contain_text("尚未核价")
        self.button("核对 A-71")
        cost = p.locator('[data-panel="costs"]')
        for term in ("125 kg", "1.3 m³", "6000", "216.67", "217 kg", "562.50", "按体积重", "20.00"):
            expect(cost).to_contain_text(term)
        self.shot("first-cost")
        self.button("确认核价")
        self.confirm()
        expect(notice).to_contain_text("已核 1/2")
        expect(notice).not_to_contain_text("已完成")
        self.assertEqual(self.db(lambda: RateHelp.objects.get().job.state), "accepted")
        self.assertEqual(self.db(lambda: row(self.people["lin"], uid))["owner"], "林悦")
        self.shot("one-of-two")
        p.set_viewport_size({"width": 390, "height": 764})
        self.button("定位待关联回价")
        expect(p.get_by_role("button", name="关联 B-29")).to_be_in_viewport()
        self.button("关联 B-29")
        self.confirm()
        expect(notice).to_contain_text("已核 1/2")
        self.button("核对 B-29 补证")
        self.button("预览变化")
        for field in ("245 kg", "125 kg", "不能用来确认本票直飞"):
            expect(p.locator("dialog")).to_contain_text(field)
        self.shot("proof-wrong-weight")
        self.button("确认办理")
        expect(p.locator(".rate-coverage")).to_contain_text("补证件数、毛重或体积与本票不符")
        self.button("核对 B-29")
        boundary = cost.locator(".rate-boundary")
        for detail in ("只确认成本", "USD 627.60", "直飞未证实"):
            expect(boundary).to_contain_text(detail)
        self.shot("proof-excluded-cost-only")
        self.button("确认核价")
        prior = p.get_by_label("办理原因", exact=True).input_value()
        self.button("展开编辑办理原因")
        expect(p.locator("dialog textarea[name=reason]")).to_have_value(prior)
        p.get_by_label("办理原因", exact=True).fill("核对安检和总价，直飞证明不符")
        self.confirm()
        expect(notice).to_contain_text("已核 2/2")
        self.button("留档 C-03")
        self.confirm()
        expect(notice).to_contain_text("已核 2/2")
        expect(notice).not_to_contain_text("尚未核价")
        self.button("定位交回按钮")
        expect(p.get_by_role("button", name="交回核价结果")).to_be_focused()
        self.shot("two-checked-after-filing")
        self.button("交回核价结果")
        self.button("展开编辑办理原因")
        note = p.locator("dialog textarea[name=reason]").input_value()
        summary = p.locator("dialog .return-facts")
        for term in ("毛重 125 kg", "计费重 217 kg", "12-28 18:00", "含安检费 USD 20.00"):
            expect(summary).to_contain_text(term)
        for term in ("C-03", "缺安检费"):
            self.assertIn(term, note)
        self.assertLessEqual(len(note), 100)
        self.assertTrue(
            p.locator("dialog textarea[name=reason]").evaluate(
                "e=>e.scrollTop===0 && e.scrollHeight<=e.clientHeight+1"
            )
        )
        self.shot("read-full-reason")
        self.assertNotIn("含安检费 USD 20.00", note)
        expect(p.locator("dialog")).to_contain_text("补证件数、毛重或体积与本票不符")
        area = p.locator("dialog textarea[name=reason]")
        long_text = "核" * 240 + "💡"
        area.fill(long_text)
        self.button("预览变化")
        expect(area).to_be_focused()
        expect(area).to_have_value(long_text)
        expect(p.locator("dialog [role=alert]").filter(has_text="超过 1 个字")).to_be_in_viewport()
        expect(p.locator(".reason-input")).to_contain_text("241 / 240 字")
        expect(summary).to_contain_text("计费重 217 kg")
        self.shot("too-long-for-review")
        area.fill(note)
        self.button("预览变化")
        expect(p.locator("dialog")).to_contain_text(note)
        self.assertEqual(self.db(lambda: RateHelp.objects.get().job.state), "accepted")

    def test_customer_and_help_deadlines_pass_separately_while_reading(self):
        def start():
            intake.configure("SHA-A", enabled=True, model=False)
            clock("10:56", advance=True)
            uid = receive(self.people, pair())
            finish_identity(self.people, uid)
            return uid

        uid = self.db(start)
        self.login("lin")
        p = self.p
        p.goto(self.live_server_url + "/inquiries/" + uid)
        self.button("请同事核价")
        p.locator("select[name=to]").select_option(str(self.people["zhou"].id))
        for time, conflict in [("10:59", False), ("11:00", True), ("11:10", True)]:
            p.locator("input[name=due_at]").fill("2026-12-14T" + time)
            self.button("预览变化")
            preview = p.locator("dialog")
            expect(preview).to_contain_text(time)
            expect(preview.locator(".clock-risk")).to_have_count(int(conflict))
            expect(preview).to_contain_text("11:00")
            if not conflict:
                expect(preview).to_contain_text("只剩 1 分钟")
            if conflict:
                expect(preview).to_contain_text("不要等核价")
            self.shot("clock-confirm-" + time.replace(":", ""))
            if time != "11:10":
                self.button("返回修改")
        self.button("确认办理")
        step = p.locator(".case-step")
        expect(step).to_contain_text("等周明接手核价")
        expect(step).to_contain_text("11:00")
        expect(step).not_to_contain_text("已超时")
        expect(step.locator(".primary")).to_have_text("核对客户回复记录")
        expect(step.locator(".reply-alert")).to_contain_text("不要等核价")
        expect(step.locator(".reply-alert")).to_contain_text("林悦")
        self.shot("before-reply-due")
        p.set_viewport_size({"width": 390, "height": 760})
        expect(step.locator(".reply-alert h2")).to_be_in_viewport()
        expect(step.locator(".reply-alert button")).to_be_in_viewport(ratio=1)
        self.shot("clock-risk-mobile")
        p.set_viewport_size({"width": 1366, "height": 768})
        self.button("查看核价进度")
        expect(p.locator(".rate-deadlines")).to_contain_text("不要等核价")
        self.shot("clock-risk-in-compare")
        other = self.new_page(390, 790)
        self.login("zhou", other)
        other.goto(self.live_server_url + "/inquiries/" + uid + "#compare")
        expect(other.locator(".rate-deadlines")).to_contain_text("林悦")
        expect(other.locator(".rate-deadlines")).to_contain_text("11:00")
        expect(other.locator(".rate-deadlines")).to_contain_text("11:10")
        expect(other.locator(".rate-deadlines button")).to_have_count(0)
        self.button("接手核价", other)
        self.confirm(other)
        expect(p.locator(".rate-decision")).to_contain_text("周明", timeout=10000)
        expect(p.locator(".rate-deadlines")).to_contain_text("不要等核价")
        self.shot("clock-risk-accepted", other)
        expect(other.locator(".rate-deadlines")).to_contain_text("林悦负责对客")
        expect(other.locator(".rate-deadlines")).not_to_contain_text("不要等核价")
        self.button("询价概览")
        self.db(lambda: clock("11:00", advance=True))
        expect(step).to_contain_text("首次回复已超时", timeout=10000)
        for term in ("林悦", "立即", "11:00", "核价交回", "11:10"):
            expect(step).to_contain_text(term)
        expect(step).not_to_contain_text("已到期")
        self.shot("reply-overdue-only")
        self.db(lambda: clock("11:10", advance=True))
        expect(step).to_contain_text("核价已到期", timeout=10000)
        expect(step).to_contain_text("首次回复已超时")
        self.shot("two-separate-deadlines")
        self.button("查看核价进度")
        expect(p.locator(".rate-deadlines")).to_contain_text("首次回复已超时")
        self.button("询价概览")
        self.button("核对客户回复记录")
        expect(p.locator(".doc-grid")).to_be_visible()
        expect(p.locator(".reply-check")).to_contain_text("未登记首次回复")
        live = self.db(lambda: row(self.people["lin"], uid))
        self.assertFalse(live["replied_at"])
        self.assertEqual(live["owner"], "林悦")
        self.assertIn("11:00", live["due_at"])
        expect(p.locator(".reply-check")).to_contain_text("未找到历史回复")
        self.shot("read-reply-evidence")
        self.button("回到本票概览")
        expect(step).to_contain_text("首次回复已超时")
        self.assertFalse(self.db(lambda: row(self.people["lin"], uid))["replied_at"])

    def test_changed_evidence_interrupts_the_actual_draft_in_comparison(self):
        self.uid = self.db(lambda: returned(self.people))
        self.login("lin")
        p = self.p
        p.goto(self.live_server_url + "/inquiries/" + self.uid + "#compare")
        p.locator('.offer[data-code="B-29"]').click()
        self.button("起草报价")
        dialog = p.locator("dialog")
        dialog.locator("[name=sale]").fill("835.77")
        dialog.locator("[name=valid_before]").fill("2026-12-26T12:00")
        dialog.locator("[name=reason]").fill("确认未含订舱等承诺")
        self.button("预览变化")
        expect(dialog).to_contain_text("835.77")
        for movement in (
            "毛重增加 120 kg",
            "计费重增加 28 kg",
            "售价减少 32.23 USD",
            "成本增加 78.40 USD",
            "预计毛利减少 110.63 USD",
        ):
            expect(dialog).to_contain_text(movement)
        self.shot("alternative-editor")
        for word in ("供应商运价", "上版售价", "868.00", "本稿拟有效", "待核实", "付款条件"):
            expect(dialog).to_contain_text(word)
        for internal in ("prior_sale", "rate_until", "待接手"):
            expect(dialog).not_to_contain_text(internal)
        self.button("确认办理")
        expect(p.locator(".drafts .customer-copy")).to_contain_text("835.77")
        receipt = p.locator(".draft-receipt")
        for term in ("B-29", "内部稿已保存", "未发送", "回执"):
            expect(receipt).to_contain_text(term)
        expect(p.locator("#notice")).to_be_empty()
        follow = p.locator(".drafts").get_by_role("link", name="核对售价与内部选用")
        expect(follow).to_be_in_viewport()
        self.shot("versioned-save")
        p.locator('.draft-row[data-code="B-29"]').first.click()
        self.db(lambda: recovery.DecisionRecovery.deliver(self, 256, "12:11"))
        expect(p.locator(".hold")).to_contain_text("旧依据已暂停", timeout=10000)
        expect(p.locator(".archived-copy")).to_contain_text("不能沿用")
        expect(p.locator(".drafts .customer-copy")).to_contain_text("835.77")
        expect(receipt).to_be_empty()
        expect(follow).to_have_count(0)
        self.shot("suspended-on-new-letter")
        self.assertEqual(self.db(lambda: row(self.people["lin"], self.uid))["gross_kg"], "245.000")

    def test_single_weight_edit_does_not_move_the_reuse_choice(self):
        self.uid = self.db(lambda: returned(self.people))
        self.db(lambda: recovery.DecisionRecovery.deliver(self, 256, "12:11"))
        p = self.p
        p.set_viewport_size({"width": 1440, "height": 900})
        self.login("lin")
        p.get_by_role("link", name="核对待办补件").click()
        form = p.locator("#in-edit")
        check = form.locator("[name=use_gross_kg]")
        reuse = form.locator("[name=reuse]")
        expect(check).to_be_visible()
        check.scroll_into_view_if_needed()
        offset = reuse.evaluate("x=>x.offsetTop")
        check.check()
        expect(reuse).not_to_be_checked()
        expect(form.locator(".in-change-summary")).to_contain_text("245 kg → 256 kg")
        self.assertLessEqual(abs(reuse.evaluate("x=>x.offsetTop") - offset), 1)
        self.shot("weight-not-authorized")

    def test_change_estimates_and_current_prices_are_not_the_same_set(self):
        self.uid = self.db(lambda: returned(self.people))
        self.login("lin")
        p = self.p
        self.db(lambda: recovery.DecisionRecovery.deliver(self, 256, "12:11"))
        impact = p.locator(".weight-impact")
        expect(impact).to_contain_text("27.50", timeout=9000)
        expect(impact).to_contain_text("30.80")
        for code in ("A-71", "B-29"):
            expect(p.locator(".omitted").filter(has_text=code)).to_have_count(0)
        self.shot("impact")
        self.assertEqual(self.db(lambda: row(self.people["lin"], self.uid))["gross_kg"], "245.000")
        recovery.DecisionRecovery.confirm_weight(self, 256)
        expect(p.get_by_role("link", name="重新安排核价")).to_be_visible()
        self.button("查看核价回执")
        prior = p.locator("dialog .return-facts")
        expect(prior).to_contain_text("毛重 245 kg")
        expect(prior).to_contain_text("不能沿用")
        expect(prior).not_to_contain_text("256 kg")
        expect(prior).not_to_contain_text("660.00")
        self.shot("prior-return-record")
        p.keyboard.press("Escape")
        p.get_by_role("link", name="重新安排核价").click()
        self.button("请同事核价")
        p.locator("dialog select[name=to]").select_option(str(self.people["zhou"].id))
        self.confirm()
        buyer = self.new_page(375, 720)
        self.login("zhou", buyer)
        lead = buyer.locator(".decision-lead")
        expect(lead).to_contain_text("245 kg")
        expect(lead).to_contain_text("256 kg")
        expect(lead).not_to_contain_text("林悦 当前负责核价")
        self.shot("changed-weight", buyer)
        buyer.get_by_role("link", name="办理核价协助").click()
        expect(buyer.locator(".handoff")).to_contain_text("245 kg")
        self.button("接手核价", buyer)
        self.confirm(buyer)
        self.button("核对 A-71", buyer)
        cost = buyer.locator('[data-panel="costs"]')
        for term in ("256 kg", "按毛重", "216.67", "660.00"):
            expect(cost).to_contain_text(term)
        self.shot("changed-cost", buyer)
