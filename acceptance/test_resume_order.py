# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""A previous desk response must not erase the next employee question."""

from playwright.sync_api import expect
from core.models import Receipt, Run
from dev.journey import drafted
from dev.scenario import clock
from runtime.assistance import work_once
from .browser import Browser
from .doubles import Reply
from .test_cowork import ASK, PROPOSAL
from .transfer import incoming


class WorkspaceRequest(Browser):
    def open_ticket(self, p):
        self.login("lin", p)
        p.locator(".record").filter(has_text="LC-184").click()
        self.button("询价助手", p)

    def submit(self, p, question):
        p.get_by_label("交代工作").fill(question)
        self.button("提问", p)
        expect(p.locator(".turn").last).to_have_attribute("data-state", "queued")

    def proposal(self, p, data):
        self.assertTrue(self.db(lambda: work_once(Reply(data))))
        last = p.locator(".turn").last
        expect(last).to_contain_text("页面已核对")
        return last.inner_text()

    def test_delayed_resume_cannot_hide_a_new_turn(self):
        self.db(lambda: drafted(self.people))
        before = self.db(Receipt.objects.count)
        self.open_ticket(self.p)
        self.submit(self.p, ASK)
        self.proposal(self.p, PROPOSAL)
        self.p.locator(".writing [name=sale]").fill("904.05")
        self.button("同步手改")
        expect(self.p.locator(".writing .sync-state")).to_contain_text("已同步")
        self.p.close()
        other = self.new_page()
        self.open_ticket(other)
        msg = "现在售价多少"
        field = other.get_by_label("交代工作")
        field.fill(msg)
        other.route(
            "**/api/workspace",
            lambda r: r.fulfill(status=503, json={"detail": "接续暂时中断"}),
            times=1,
        )
        self.button("接续任务", other)
        expect(other.locator("#notice")).to_contain_text("接续暂时中断")
        expect(field).to_have_value(msg)
        expect(field).to_be_editable()
        held = []
        other.route("**/api/workspace", lambda route: held.append(route), times=1)
        with other.expect_request("**/api/workspace"):
            self.button("接续任务", other)
        (route,) = held
        snapshot = route.fetch()
        paused = field.evaluate("el=>!!el.closest('[inert]') || el.disabled || el.readOnly")
        try:
            if not paused:
                self.submit(other, msg)
                self.assertEqual(self.db(Run.objects.count), 2)
        finally:
            route.fulfill(response=snapshot)
        expect(other.locator(".tabs .active")).to_have_text("采购比选")
        if not paused:
            self.shot("resume-lost-turn", other)
            print("server", self.db(Run.objects.count), "visible", other.locator(".turn").count())
        self.assertTrue(paused, "接续期间旧快照仍可发问")
        self.assertEqual(self.db(Run.objects.count), 1)
        expect(field).to_have_value(msg)
        expect(other.locator(".writing [name=sale]")).to_have_value("904.05")
        self.submit(other, msg)
        result = self.proposal(
            other, {"goals": [{"part": msg, "tasks": ["readback"]}], "tab": "compare"}
        )
        self.assertIn("904.05", result)
        self.assertEqual(self.db(Run.objects.count), 2)
        expect(other.locator(".turn")).to_have_count(2)
        self.assertEqual(self.db(Receipt.objects.count), before)
        self.shot("resume-visible-turn", other)

    def test_different_clarifications_stay_distinct(self):
        def prepare():
            uid, _ = drafted(self.people)
            clock("13:00", advance=True)
            user = self.people["lin"]
            incoming(user, uid, "LC-184 请增加目的地送仓。")
            incoming(user, uid, "LC-184 毛重待确认，正在复称。", at="12:18")

        self.db(prepare)
        self.open_ticket(self.p)
        msg = "现在能选用哪家，有什么变化"
        self.submit(self.p, msg)
        result = self.proposal(
            self.p, {"goals": [{"part": msg, "tasks": ["compare", "changes"]}], "tab": "compare"}
        )
        self.shot("separate-reasons")
        self.assertNotIn("中转限制待客户澄清", result)
        for expected in ("直达优先", "送仓地址", "明确数量", "0 份可核价"):
            self.assertIn(expected, result)
