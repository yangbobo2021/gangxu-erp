# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Compare the feedback seen by two people with the job actually created."""

from django.test import override_settings
from playwright.sync_api import expect

from dev.journey import row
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
        self.button("核实客户与付款方")
        dialog = p.locator("dialog")
        expect(dialog).to_contain_text("付款条件")
        expect(dialog).not_to_contain_text("待核项")
        self.button("确认办理")
        card = p.locator(".case-step")
        expect(card).to_contain_text("中转")
        self.shot("decide-requirement")
        card.get_by_role("button").first.click()
        expect(dialog.locator("[name=transfer_policy]")).to_be_in_viewport()
        expect(dialog.locator("[name=d_preference]")).to_have_value("")
        self.shot("choose-condition")
        dialog.get_by_label("中转条件", exact=True).select_option("prefer_direct")
        expect(dialog).to_contain_text("不代表客户同意中转")
        self.button("采信本组登记值")
        self.button("预览变化")
        expect(dialog).to_contain_text("中转仅作备选")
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
        self.button("确认核价")
        self.confirm()
        expect(notice).to_contain_text("已核 1/2")
        expect(notice).not_to_contain_text("已完成")
        self.assertEqual(self.db(lambda: RateHelp.objects.get().job.state), "accepted")
        self.assertEqual(self.db(lambda: row(self.people["lin"], uid))["owner"], "林悦")
        self.shot("one-of-two")
