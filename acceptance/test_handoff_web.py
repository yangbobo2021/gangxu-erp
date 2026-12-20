# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from playwright.sync_api import expect

from dev.scenario import clock, intake
from modules.inquiry.models import Inquiry

from .browser import Browser


class Handoff(Browser):
    def test_browser_accounts_share_one_result(self):
        other = self.db(lambda: Inquiry.objects.values().get(team_id="SHA-B"))
        p = self.p
        self.login("su")
        self.button("登记询价")
        for name, value in self.db(intake).items():
            if name in ("to", "route", "service"):
                continue
            p.locator(f'input[name="{name}"]').fill(value[:16] if name.endswith("_at") else str(value))
        p.get_by_label("派给").select_option(label="林悦 · 销售")
        self.button("预览变化")
        expect(p.locator("dialog")).to_contain_text("林悦")
        self.assertFalse(self.db(lambda: Inquiry.objects.filter(team_id="SHA-A").exists()))
        self.button("返回修改")
        self.assertEqual(p.locator("[name=reference]").input_value(), "LC-184")
        self.confirm()
        expect(p.locator("main")).to_contain_text("林悦 明确接手前")
        self.shot("q01-duty")
        self.assertEqual(
            self.db(
                lambda: Inquiry.objects.select_related("owner", "pending").get(team_id="SHA-A")
            ).owner.name,
            "苏禾",
        )
        self.button("退出登录")
        expect(p.locator("#login")).to_be_visible()
        self.db(lambda: clock("10:35", advance=True))
        hand = self.new_page(390, 844)
        self.login("lin", hand)
        hand.get_by_text("待我接手", exact=False).click()
        self.shot("q01-mobile-list", hand)
        hand.locator(".record").click()
        self.button("确认接手", hand)
        hand.get_by_label("办理原因").fill("我来核实客户要求")
        self.confirm(hand)
        expect(hand.locator("main")).to_contain_text("我来核实客户要求")
        self.shot("q01-mobile-record", hand)
        q = self.db(lambda: Inquiry.objects.select_related("owner", "pending").get(team_id="SHA-A"))
        self.assertEqual((q.owner.name, q.pending, q.version), ("林悦", None, 2))
        self.button("更正毛重", hand)
        hand.get_by_label("新毛重").fill("245")
        hand.get_by_label("依据").fill("客户更正")
        hand.get_by_label("办理原因").fill("原件复核")
        self.confirm(hand)
        self.button("责任履历", hand)
        hand.get_by_text("核对变化和回执").first.click()
        expect(hand.locator("main")).to_contain_text("120.000 → 245.000")
        self.login("chen")
        self.button("离岗与替补")
        p.get_by_label("停权人员").select_option(label="林悦 · 销售")
        p.get_by_label("替补", exact=True).select_option(label="苏禾 · 值班客服")
        p.get_by_label("办理原因").fill("离岗")
        self.confirm()
        self.button("刷新", hand)
        expect(hand.locator("#login")).to_be_visible()
        q = self.db(lambda: Inquiry.objects.select_related("owner").get(pk=q.pk))
        self.assertEqual((q.owner.name, q.version, q.due_at), ("苏禾", 4, clock("11:00")))
        self.assertEqual(self.db(lambda: Inquiry.objects.values().get(team_id="SHA-B")), other)
