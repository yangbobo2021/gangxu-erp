# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from playwright.sync_api import expect
from core.models import Receipt
from dev.journey import drafted, row
from dev.scenario import act, clock
from modules.parties.models import Contact
from .browser import Browser
from .transfer import incoming


class QuantityDesk(Browser):
    def test_pending_weight_and_current_role_are_visible(self):
        def prepare():
            uid, _ = drafted(self.people)
            lin = self.people["lin"]
            Contact.objects.filter(account__code="A-017").update(roles=["inquire"])
            act(
                lin,
                "party.confirm",
                {
                    "inquiry": uid,
                    "link": row(lin, uid)["checks"]["cargo"]["link"],
                    "reason": "确认当前询价身份",
                },
            )
            clock("13:00", advance=True)
            return incoming(lin, uid, "LC-184 毛重正在过磅，暂缓核对。")

        doc = self.db(prepare)
        self.login("lin")
        p = self.p
        p.locator(".record").filter(has_text="LC-184").click()
        expect(p.locator(".hold")).to_contain_text("毛重")
        expect(p.locator(".hold")).to_contain_text("林悦")
        expect(p.locator(".hold")).not_to_contain_text("中转")
        expect(p.locator("main")).to_contain_text("仅可询价")
        self.shot("quantity-pause", p)
        self.button("核对来件")
        expect(p.locator(".original")).to_have_attribute("data-origin", doc)
        expect(p.locator(".original")).to_contain_text("过磅")
        before = self.db(Receipt.objects.count)
        self.button("逐项核实")
        p.locator("[name=d_gross_kg]").select_option("accept")
        p.get_by_label("办理原因").fill("查看未确认的数量")
        self.button("预览变化")
        expect(p.locator("dialog .error")).to_contain_text("更改授权")
        self.assertEqual(self.db(Receipt.objects.count), before)
