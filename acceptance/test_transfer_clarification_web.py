# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
import os

from playwright.sync_api import expect

from core.models import Receipt
from dev.journey import row
from dev.scenario import clock
from .browser import Browser
from .transfer import incoming, proof, revised


class OpenQuestionBrowser(Browser):
    def test_stop_or_swap_requires_customer_clarification_in_the_browser(self):
        uid, _ = self.db(lambda: revised(self.people))
        phrase = "客户要求不能更换飞机"

        def prepare():
            clock("12:12", advance=True)
            incoming(self.people["lin"], uid, "LC-184 " + phrase)
            proof(self.people["zhou"], uid)
            return Receipt.objects.count()

        count = self.db(prepare)
        p = self.p
        self.login("lin")
        p.locator(".record").filter(has_text="LC-184").click()
        for question in ("经停不换机", "同航班号换机", "适用区段"):
            expect(p.locator(".hold")).to_contain_text(question)
        self.button("核对来件")
        self.button("逐项核实")
        p.locator("[name=d_preference]").select_option("accept")
        p.locator("[name=v_preference]").fill(phrase)
        p.get_by_label("中转条件", exact=True).select_option("no_transfer")
        p.get_by_label("办理原因").fill("按来件处理")
        self.button("预览变化")
        expect(p.locator("dialog .error")).to_contain_text("不足以确认")
        self.assertEqual(self.db(Receipt.objects.count), count)
        p.get_by_label("中转条件", exact=True).select_option("clarify")
        self.button("预览变化")
        expect(p.locator("dialog")).to_contain_text("待客户澄清")
        expect(p.locator("dialog")).to_contain_text(phrase)
        self.button("确认办理")
        expect(p.locator("dialog")).not_to_be_visible()
        self.button("询价概览")
        expect(p.locator("main")).to_contain_text(phrase)
        self.assertEqual(self.db(lambda: row(self.people["lin"], uid))["transfer_policy"], "clarify")
        self.button("采购比选")
        p.locator(".offer[data-code='B-29']").click()
        expect(p.locator(".compare")).to_contain_text("0 份可核价")
        expect(p.locator(".proof")).to_contain_text("补证相符")
        expect(p.locator("[data-panel=costs]")).to_contain_text("待客户澄清")
        expect(p.get_by_role("button", name="起草报价")).to_have_count(0)
        expect(p.locator(".offer[data-code='B-29']")).to_contain_text("待澄清")
        if os.getenv("GX_SHOTS"):
            expect(p.locator("#notice")).to_have_css("opacity", "0", timeout=8000)
        self.shot("q12-open-question")
