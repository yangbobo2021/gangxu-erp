# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from hashlib import sha256

from playwright.sync_api import expect

from dev.scenario import act, intake, FIXTURES

from .browser import Browser


class WebSource(Browser):
    def test_get_the_actual_source(self):
        p = self.p
        self.db(lambda: act(self.people["su"], "inquiry.register", intake()))
        self.login("su")
        p.locator(".record").click()
        self.button("客户原件")
        self.button("关联来件")
        p.get_by_label("来件", exact=True).select_option("01-LC184.eml")
        p.get_by_label("关联原因").fill("客户参考一致")
        self.confirm()
        expect(p.locator(".original")).to_contain_text("优先")
        p.locator(".part summary").click()
        with p.expect_download() as result:
            p.get_by_text("下载附件").click()
        disk = (FIXTURES / "Packing-List-LC184.pdf").read_bytes()
        self.assertEqual(sha256(result.value.path().read_bytes()).digest(), sha256(disk).digest())
        self.shot("q02-document")
        self.button("询价概览")
        self.button("核实客户与付款方")
        self.button("确认办理")
        expect(p.locator("#identity-status")).to_have_text("已核实")
        self.button("客户原件")
        self.button("纠正关联")
        p.get_by_label("关联原因").fill("误关联演练")
        self.confirm()
        expect(p.locator(".empty")).to_contain_text("没有可见原件")
        self.button("询价概览")
        expect(p.locator("#identity-status")).to_have_text("待核实")
