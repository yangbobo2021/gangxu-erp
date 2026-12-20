# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from django.test import override_settings
from playwright.sync_api import expect

from dev.scenario import act, attach, intake
from .browser import Browser


class VerifyBrowser(Browser):
    @override_settings(GX_HIDDEN=set())
    def test_manual_resolve_conflict(self):
        def setup():
            q = act(self.people["su"], "inquiry.register", intake())["object"]
            attach(self.people["su"], q, 13)

        self.db(setup)
        p = self.p
        self.login("su")
        p.locator(".record").click()
        self.button("客户原件")
        self.button("逐项核实")
        expect(p.locator("dialog")).to_contain_text("120 / 125")
        self.button("全部标为采信")
        p.get_by_label("办理原因").fill("原件校核")
        self.button("预览变化")
        expect(p.locator("dialog .error")).to_contain_text("存在差异")
        expect(p.locator("dialog .error")).to_be_in_viewport(ratio=1)
        self.shot("q06-conflict")
        p.locator("[name=v_gross_kg]").fill("125")
        p.locator("[name=resolution]").fill("客户确认按第一版装箱单")
        self.confirm()
        self.button("询价概览")
        expect(p.locator("main")).to_contain_text("125 kg")
        expect(p.locator("main")).to_contain_text("要求已核实")
