# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from playwright.sync_api import expect

from core.models import Receipt
from dev.journey import drafted
from runtime.assistance import work_once
from .browser import Browser
from .doubles import Reply
from .test_cowork import ASK, PROPOSAL


class Interaction(Browser):
    def prepare(self):
        self.uid, _ = self.db(lambda: drafted(self.people))
        self.login("lin")
        self.p.locator(".record").filter(has_text="LC-184").click()
        self.button("询价助手")
        return self.db(Receipt.objects.count)

    def submit(self, page, question, proposal):
        page.get_by_label("交代工作").fill(question)
        self.button("提问", page)
        expect(page.locator(".turn").last).to_have_attribute("data-state", "queued")
        model = Reply(proposal)
        self.assertTrue(self.db(lambda: work_once(model)))
        expect(page.locator(".turn").last).to_contain_text("页面已核对")
        return model.last

    def test_open_focus_sync_restore_and_confirm(self):
        before = self.prepare()
        p = self.p
        self.submit(p, ASK, PROPOSAL)
        expect(p.locator(".offer[aria-pressed=true]")).to_have_attribute("data-code", "B-29")
        expect(p.locator("[data-panel=terms]")).to_contain_text("B-29")
        expect(p.locator(".turn").last).to_contain_text("林悦")
        expect(p.locator(".turn").last).to_contain_text("627.60")
        expect(p.locator(".writing [name=sale]")).to_have_value("868.00")
        self.shot("v01-desk")
        p.locator(".writing [name=sale]").fill("891.70")
        p.locator(".writing [name=valid_before]").fill("2026-12-15T16:00")
        p.locator(".writing [name=reason]").fill("只交内部复核")
        self.button("同步手改")
        expect(p.locator(".writing .sync-state")).to_contain_text("已同步")
        expect(p.locator("#ask .sync-state")).to_contain_text("已同步")
        self.button("定位原件")
        expect(p.locator(".original")).to_contain_text("B-29")
        self.button("全部询价")
        p.close()
        phone = self.new_page(390, 844)
        self.login("lin", phone)
        phone.locator(".record").filter(has_text="LC-184").click()
        self.button("询价助手", phone)
        self.button("接续任务", phone)
        expect(phone.locator(".tabs .active")).to_have_text("采购比选")
        expect(phone.locator(".offer[aria-pressed=true]")).to_have_attribute("data-code", "B-29")
        price = phone.locator(".writing [name=sale]")
        expect(price).to_be_visible()
        expect(price).to_have_value("891.70")
        self.assertTrue(
            price.evaluate(
                "el=>{const r=el.getBoundingClientRect();return document.elementFromPoint(r.x+12,r.y+12)===el}"
            )
        )
        import os

        if directory := os.environ.get("GX_SHOTS"):
            phone.screenshot(path=directory + "/v01-phone.png")
        last = self.submit(
            phone,
            "我填了多少",
            {"goals": [{"part": "我填了多少", "tasks": ["readback"]}], "tab": "compare"},
        )
        self.assertIn("891.70", last)
        expect(phone.locator(".turn").last).to_contain_text("891.70")
        self.assertEqual(self.db(Receipt.objects.count), before)
        self.button("收起助手", phone)
        self.button("预览变化", phone)
        expect(phone.locator("dialog")).to_contain_text("891.70")
        self.button("确认办理", phone)
        expect(phone.locator(".drafts")).to_contain_text("264.10")
        self.assertEqual(self.db(Receipt.objects.count), before + 1)

    def test_delayed_answer_missing_ack_then_retry_no_second_call(self):
        before = self.prepare()
        p = self.p
        p.route("**/api/land", lambda route: route.fulfill(status=409, json={"detail": "页面回报中断"}))
        p.get_by_label("交代工作").fill(ASK)
        self.button("提问")
        expect(p.locator(".turn").last).to_have_attribute("data-state", "queued")
        model = Reply(PROPOSAL)
        self.assertTrue(self.db(lambda: work_once(model)))
        expect(p.locator("#notice")).to_have_text("页面回报中断")
        expect(p.locator(".turn").last).to_contain_text("尚未确认页面落点")
        expect(p.locator(".tabs .active")).to_have_text("询价概览")
        p.unroute("**/api/land")
        self.button("接续任务")
        expect(p.locator(".turn").last).to_contain_text("页面已核对")
        expect(p.locator(".tabs .active")).to_have_text("采购比选")
        self.assertEqual(self.db(Receipt.objects.count), before)
        self.assertFalse(self.db(lambda: work_once(model)))
        self.assertEqual(model.calls, 1)
