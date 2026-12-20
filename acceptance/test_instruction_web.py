# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from playwright.sync_api import expect
from dev.journey import drafted, row
from dev.scenario import clock
from .browser import Browser
from .transfer import incoming, read


class PricingHoldDesk(Browser):
    def test_owner_explicitly_resumes_from_new_original(self):
        def prepare():
            uid, _ = drafted(self.people)
            clock("13:00", advance=True)
            owner = self.people["lin"]
            incoming(owner, uid, "LC-184 请暂停报价，等我另行通知。")
            source = incoming(owner, uid, "LC-184 可以继续报价。", at="12:56")
            return uid, source

        uid, source = self.db(prepare)
        phone = self.new_page(390, 844)
        self.login("lin", phone)
        phone.locator(".record").filter(has_text="LC-184").click()
        expect(phone.locator(".hold")).to_contain_text("暂停核价")
        self.button("客户原件", phone)
        expect(phone.locator(".original")).to_have_attribute("data-origin", source)
        self.button("逐项核实", phone)
        box = phone.get_by_role("checkbox", name="核实本票较新原件已明确允许继续")
        expect(box).not_to_be_checked()
        box.check()
        phone.get_by_label("办理原因").fill("核对客户已允许恢复")
        self.shot("resume-pricing", phone)
        self.button("预览变化", phone)
        expect(phone.locator("dialog")).to_contain_text("核实客户恢复核价")
        self.assertTrue(self.db(lambda: row(self.people["lin"], uid)["holds"]))
        self.button("确认办理", phone)
        expect(phone.locator(".hold")).to_have_count(0)
        self.button("采购比选", phone)
        expect(phone.locator(".offer").filter(has_text="B-29")).to_contain_text("可核价")
        self.assertFalse(
            any(r["current"] for r in self.db(lambda: read(self.people["zhou"], uid, "drafts")))
        )
