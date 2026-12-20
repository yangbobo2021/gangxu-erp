# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Real browser holds one page load while a newly arrived letter becomes visible."""

from playwright.sync_api import expect
from acceptance.browser import Browser
from dev.scenario import act, attach, clock, intake


class Navigation(Browser):
    def test_arriving_mail_uses_new_page(self):
        def prepare():
            uid = act(self.people["su"], "inquiry.register", intake())["object"]
            attach(self.people["su"], uid, 1)

        self.db(prepare)
        self.login("su")
        p = self.p
        p.locator(".record").click()
        self.button("客户原件")
        expect(p.locator(".original")).to_be_visible()
        self.db(lambda: clock("10:40", advance=True))
        held = []
        p.route("**/api/page", lambda route: held.append(route), times=1)
        with p.expect_request("**/api/page"):
            self.button("客户原件")
        p.wait_for_function("location.hash==='#sources'")
        old = p.locator("[data-act=evidence-form][data-id='mail.link']")
        try:
            pending = old.evaluate("button=>Boolean(button.closest('[inert]')) || button.disabled")
            if not pending:
                old.click()
                print("old options", p.locator("dialog option").all_text_contents())
                self.shot("navigation-red")
        finally:
            self.assertEqual(len(held), 1)
            held[0].continue_()
        self.assertTrue(pending, "旧快照在新页面加载期间仍能操作")
        expect(p.locator("dialog")).not_to_be_visible()
        self.button("关联来件")
        expect(p.locator("dialog option[value='06-first-reply.eml']")).to_have_count(1)
        self.shot("navigation-arrival")

    def test_failed_navigation_restores_previous_object(self):
        uid = self.db(lambda: act(self.people["su"], "inquiry.register", intake())["object"])
        self.login("su")
        p = self.p
        p.locator(".record").click()
        expect(p.locator(".heading h1")).to_have_text("LC-184")
        p.route(
            "**/api/page",
            lambda route: route.fulfill(status=503, json={"detail": "暂时无法加载页面"}),
            times=1,
        )
        self.button("客户原件")
        expect(p.locator("#notice")).to_have_text("暂时无法加载页面")
        expect(p.locator(".tabs .active")).to_have_text("询价概览")
        self.assertIn("/inquiries/" + uid + "#summary", p.url)
        self.button("客户原件")
        expect(p.locator(".tabs .active")).to_have_text("客户原件")
