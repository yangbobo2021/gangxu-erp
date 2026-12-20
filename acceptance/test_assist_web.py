# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from playwright.sync_api import expect

from core.agent import Offline
from dev.scenario import act, attach, intake
from runtime.assistance import work_once
from .browser import Browser
from .doubles import Reply


class WebProposal(Browser):
    def prepare(self):
        q = act(self.people["su"], "inquiry.register", intake())["object"]
        attach(self.people["su"], q, 1)

    def test_queued_worker_then_offline(self):
        self.db(self.prepare)
        self.login("su")
        p = self.p
        p.locator(".record").click()
        self.button("客户原件")
        self.button("提取候选")
        expect(p.locator(".extraction")).to_have_attribute("data-state", "queued")
        core = Reply(
            {"items": [{"field": "gross_kg", "value": "120", "source": "p1", "quote": "120 kg gross"}]}
        )
        self.db(lambda: work_once(core))
        expect(p.locator(".extraction")).to_have_attribute("data-state", "ready")
        p.locator(".candidate").click()
        expect(p.locator(".part mark")).to_have_text("120 kg gross")
        p.reload()
        expect(p.locator(".candidate")).to_be_visible()
        self.button("提取候选")
        expect(p.locator(".extraction")).to_have_attribute("data-state", "queued")
        self.db(lambda: work_once(Offline()))
        expect(p.locator(".extraction")).to_contain_text("模型未启用")
        expect(p.get_by_text("下载原始邮件")).to_be_visible()
