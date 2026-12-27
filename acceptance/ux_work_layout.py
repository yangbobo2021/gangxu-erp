# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Check each real surface on the same narrow screen, including actual keyboard focus."""

from django.test import override_settings
from playwright.sync_api import expect

from dev.returned import returned
from .browser import Browser
from . import three_desk_probe as journey


@override_settings(GX_MR_RATES=True)
class WorkLayout(Browser):
    def phones(self, name, role):
        p = self.p
        for width, height in [(320, 640), (390, 766), (768, 900), (970, 630)]:
            p.set_viewport_size({"width": width, "height": height})
            p.locator("html").evaluate("el=>el.style.fontSize='125%'")
            self.shot(f"{name}-{width}")
            self.assertIn(role, p.locator(".profile").first.inner_text())
            if width <= 390:
                badge = p.get_by_text("演练", exact=True).first
                expect(badge).to_be_in_viewport(ratio=1)
            for item in p.locator(".tabs button,.profile button,[data-in=mode],.top .launch").all():
                if not item.is_visible():
                    continue
                box = item.bounding_box()
                if "launch" in (item.get_attribute("class") or "").split():
                    self.assertLessEqual(box["height"], 48)
                self.assertGreaterEqual(box["x"], 0)
                self.assertLessEqual(box["x"] + box["width"], width + 0.5)

    def test_queue_to_clarification_and_keyboard_return(self):
        self.db(lambda: journey.ThreeDesks.prepare(self))
        self.p.set_viewport_size({"width": 390, "height": 766})
        self.login("su")
        self.p.locator(".in-ticket").filter(has_text="LC-184").click()
        self.phones("intake", "值班客服")
        self.p.set_viewport_size({"width": 320, "height": 640})
        ask = self.p.get_by_role("button", name="看询问草稿并设提醒")
        expect(self.p.locator(".in-phase")).to_contain_text("不要联系真实客户")
        expect(self.p.locator(".in-phase")).to_be_in_viewport(ratio=1)
        expect(ask).to_be_in_viewport(ratio=1)
        ask.focus()
        self.p.keyboard.press("Enter")
        expect(self.p.locator("dialog")).to_contain_text("含包装")
        self.p.keyboard.press("Escape")
        expect(ask).to_be_focused()
        self.assertTrue(ask.evaluate("b=>b.matches(':focus-visible')"))

    def test_rates_to_decisions_keep_the_same_role(self):
        uid = self.db(lambda: returned(self.people))
        self.p.set_viewport_size({"width": 390, "height": 766})
        self.login("zhou")
        self.phones("decisions", "采购")
        self.p.goto(self.live_server_url + "/inquiries/" + uid + "#compare")
        expect(self.p.locator(".tabs")).to_be_visible()
        selected = self.p.locator(".offer[aria-pressed=true]")
        expect(selected).to_have_count(1)
        expect(selected.get_by_text("正在查看", exact=True)).to_be_visible()
        self.phones("rates", "采购")
