# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""The customer may reply between preview and the physical click."""

from django.test import override_settings
from playwright.sync_api import expect
from core.models import Receipt
from .browser import Browser
from . import three_desk_probe


@override_settings(GX_MR_RATES=True)
class ReminderResult(Browser):
    def plan(self):
        self.db(lambda: three_desk_probe.ThreeDesks.prepare(self))
        p = self.p
        p.set_viewport_size(dict(width=1440, height=900))
        self.login("su")
        self.button("约定复查")
        p.locator("dialog [name=next_check]").fill("2026-12-24T12:26")
        p.locator("dialog textarea").fill("等客户补充原件")
        self.button("预览变化")
        button = p.get_by_role("button", name="确认办理", exact=True)
        expect(button).to_be_visible()
        expect(p.locator("dialog")).to_contain_text("12:26")
        self.assertEqual(self.count(), 0)
        return button

    def count(self):
        return self.db(lambda: Receipt.objects.filter(action="intake.wait").count())

    def reply(self):
        self.db(
            lambda: self.box.deliver(
                "12:12", "Re: LC-184", "确认 LC-184 毛重 125 kg，体积 1.3 m³，2026-12-29 09:00 货好。"
            )
        )

    def test_customer_first_old_click_cannot_hide_the_unset_reminder(self):
        button = self.plan()
        p = self.p
        box = button.bounding_box()
        self.shot("proposed")
        self.reply()
        expect(button).not_to_be_visible(timeout=13000)
        expect(p.locator("dialog")).to_contain_text("本票有新资料")
        self.shot("paused")
        p.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        # A click intended for the old action must not advance to another screen.
        expect(p.locator("dialog[open]")).to_contain_text("本次未设置提醒")
        self.shot("after-old-click")
        self.button("核对新资料")
        expect(p.locator(".in-mails")).to_contain_text("确认 LC-184 毛重 125 kg")
        status = p.locator("#work [role=status]").filter(has_text="本次未设置提醒")
        expect(status).to_be_visible()
        expect(status).to_contain_text("12:26")
        self.shot("rechecked")
        expect(p.locator(".in-times")).to_contain_text("苏禾")
        expect(p.locator(".in-times")).to_contain_text("14:10")
        self.assertEqual(self.count(), 0)
        p.locator(".in-ticket").filter(has_text="LC-185").click()
        expect(p.locator(".in-mails")).to_contain_text("60 kg")
        expect(p.locator("#work")).not_to_contain_text("本次未设置提醒")

    def test_confirmed_first_persists_across_reload_then_ends_on_reply(self):
        self.plan().click()
        p = self.p
        expect(p.locator("#in-receipt")).to_contain_text("已设工作台提醒")
        p.reload()
        expect(p.locator(".in-times")).to_contain_text("12:26")
        expect(p.locator(".in-times")).to_contain_text("14:10")
        self.assertEqual(self.count(), 1)
        self.shot("scheduled")
        self.reply()
        expect(p.locator(".in-next")).to_contain_text("原 12-24 12:26 跟进提醒已结束", timeout=13000)
        expect(p.locator(".in-times")).to_contain_text("14:10")
        expect(p.locator("#work")).not_to_contain_text("本次未设置提醒")
        self.assertEqual(self.count(), 1)
        self.shot("ended")
