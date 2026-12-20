# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from playwright.sync_api import expect

from dev.journey import offered
from modules.procurement.models import Selection
from .browser import Browser


class RateBrowser(Browser):
    def test_buyer_checks_and_selects_the_focused_row(self):
        uid, _ = self.db(lambda: offered(self.people, ordered=(9, 8, 7)))
        self.login("zhou")
        p = self.p
        p.locator(".record").filter(has_text="LC-184").click()
        self.button("采购比选")
        expect(p.locator("[data-panel=costs]")).to_contain_text("562.50")
        p.locator(".offer[data-code='C-03']").click()
        expect(p.locator("[data-panel=costs]")).to_contain_text("服务范围不同")
        expect(p.get_by_role("button", name="确认核价")).to_have_count(0)
        self.button("按时效")
        p.locator(".offer[data-code='B-29']").click()
        expect(p.locator("[data-panel=terms]")).to_contain_text("2.80")
        self.button("确认核价")
        p.get_by_label("办理原因").fill("原始回价与要求一致")
        self.confirm()
        expect(p.locator(".offer[data-code='B-29']")).to_contain_text("已核价")
        self.shot("q11-comparison")
        self.button("选用方案")
        p.get_by_label("办理原因").fill("优先采用两天方案")
        self.confirm()
        expect(p.locator(".offer[data-code='B-29']")).to_contain_text("已选用")
        self.assertEqual(self.db(lambda: Selection.objects.get(inquiry=uid).facts["code"]), "B-29")
        self.button("定位原件")
        expect(p.locator(".original h3")).to_contain_text("B-29")
