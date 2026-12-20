# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Actual browser controls and receipt changes, using the offline proposal double only."""

import os

from playwright.sync_api import expect

from core.models import Receipt
from dev.journey import make_drafts, row
from dev.scenario import clock
from runtime.assistance import work_once
from .browser import Browser
from .doubles import Reply
from .transfer import detach, hard_limit, incoming, proof, revised


class TransferDesk(Browser):
    def phone_shot(self, name, phone):
        if os.getenv("GX_SHOTS"):
            expect(phone.locator("#notice")).to_have_css("opacity", "0", timeout=8000)
        self.shot(name, phone)

    def open(self, role, p):
        self.login(role, p)
        p.locator(".record").filter(has_text="LC-184").click()

    def ask(self, p, question, **options):
        before = self.db(Receipt.objects.count)
        self.button("询价助手", p)
        p.get_by_label("交代工作").fill(question)
        self.button("提问", p)
        turn = p.locator(".turn").last
        expect(turn).to_have_attribute("data-state", "queued")
        tasks = ["compare", "prefill"] if "sale" in options else ["compare"]
        answer = Reply(
            {
                "goals": [{"part": question, "tasks": tasks}],
                "tab": "compare",
                "columns": ["code", "transfer", "status", "cost"],
                **options,
            }
        )
        self.assertTrue(self.db(lambda: work_once(answer)))
        expect(turn).to_contain_text("页面已核对")
        self.assertEqual(before, self.db(Receipt.objects.count))
        self.assertIn("transfer_policy", answer.last)
        self.assertNotIn("transfer_sources", answer.last)
        return turn

    def test_owner_confirm_on_phone_and_buyer_checks_the_proof(self):
        uid, _ = self.db(lambda: revised(self.people))
        phrase = "全程不接受任何转机"

        def prepare():
            clock("12:10", advance=True)
            return incoming(self.people["lin"], uid, "LC-184 新要求，" + phrase + "。")

        request = self.db(prepare)
        phone = self.new_page(390, 844)
        self.open("lin", phone)
        self.button("核对来件", phone)
        expect(phone.locator(".original")).to_have_attribute("data-origin", request)
        self.button("逐项核实", phone)
        phone.locator("[name=d_preference]").select_option("accept")
        phone.locator("[name=v_preference]").fill(phrase)
        phone.get_by_label("办理原因").fill("逐字对照运输要求")
        self.button("预览变化", phone)
        expect(phone.locator("dialog .error")).to_contain_text("明确核实中转条件")
        phone.get_by_label("中转条件", exact=True).select_option("no_transfer")
        expect(phone.locator("dialog .error")).to_be_empty()
        self.phone_shot("q12-review-phone", phone)
        self.button("预览变化", phone)
        expect(phone.locator("dialog")).to_contain_text("全程禁止中转")
        expect(phone.locator("dialog")).to_contain_text(phrase)
        self.button("确认办理", phone)
        expect(phone.locator("dialog")).not_to_be_visible()
        self.button("采购比选", phone)
        expect(phone.locator(".compare")).to_contain_text("0 份可核价")
        self.phone_shot("q12-blocked-phone", phone)
        self.assertEqual(self.db(lambda: row(self.people["lin"], uid))["transfer_policy"], "no_transfer")
        p = self.p
        self.open("zhou", p)
        self.button("采购比选")
        expect(p.locator(".condition")).to_contain_text("全程禁止中转")
        expect(p.locator("[data-panel=costs]")).to_contain_text("冲突")
        b = p.locator(".offer[data-code='B-29']")
        b.click()
        expect(b).to_contain_text("待补证")
        expect(p.locator("[data-panel=costs]")).to_contain_text("全程直飞证明")
        expect(p.get_by_role("button", name="确认核价")).to_have_count(0)
        turn = self.ask(p, "现在还有哪些回价能用？")
        for item in ("0 份可核价", "冲突", "待补证", "服务范围不同"):
            expect(turn).to_contain_text(item)
        expect(p.locator(".compare")).to_contain_text("临时比选")
        self.shot("q12-blocked-desk")
        self.button("还原标准比选")
        self.button("收起助手")
        link = self.db(lambda: proof(self.people["zhou"], uid))
        self.button("刷新")
        expect(b).to_contain_text("706.00")
        b.click()
        expect(p.locator(".proof")).to_contain_text("本批直飞补证相符")
        self.shot("q12-evidence-desk")
        self.button("定位补证")
        expect(p.locator(".original")).to_have_attribute("data-origin", link)
        expect(p.locator(".original")).to_contain_text("直接回复")
        self.button("采购比选")
        self.button("核对客户要求")
        expect(p.locator(".original")).to_have_attribute("data-origin", request)
        self.button("采购比选")
        b.click()
        self.button("确认核价")
        p.get_by_label("办理原因").fill("逐项核实本批补证")
        self.button("预览变化")
        expect(p.locator("dialog")).to_contain_text("本批直飞补证相符")
        self.button("确认办理")
        expect(b).to_contain_text("已核价")
        self.button("刷新", phone)
        phone.locator(".offer[data-code='B-29']").click()
        self.button("起草报价", phone)
        phone.locator("[name=sale]").fill("870")
        phone.locator("[name=valid_before]").fill("2026-12-15T16:00")
        phone.get_by_label("办理原因").fill("本票直飞方案")
        self.confirm(phone)
        expect(phone.locator(".customer-copy")).to_contain_text("全程禁止中转")
        expect(phone.locator(".customer-copy")).not_to_contain_text("706.00")
        self.phone_shot("q12-draft-phone", phone)
        self.button("直飞补证", phone)
        expect(phone.locator(".original")).to_have_attribute("data-origin", link)

    def test_revoked_proof_removes_prefill_and_stale_draft(self):
        uid, _ = self.db(lambda: revised(self.people))
        self.db(lambda: hard_limit(self.people, uid))
        link = self.db(lambda: proof(self.people["zhou"], uid))
        self.db(lambda: make_drafts(self.people, uid, codes=("B-29",)))
        p = self.p
        self.open("lin", p)
        self.ask(p, "比较乙，预填售价 899", codes=["B-29"], sale="899")
        expect(p.locator(".writing [name=sale]")).to_have_value("899.00")
        self.db(lambda: detach(self.people["zhou"], link))
        self.button("刷新")
        expect(p.locator("#copilot")).to_contain_text("隔离旧预填")
        expect(p.locator(".writing")).to_have_count(0)
        self.button("收起助手")
        self.button("内部草稿")
        expect(p.locator(".drafts")).to_contain_text("已失效")
        expect(p.locator(".drafts a[download]")).to_have_attribute("href", f"/api/original/{link}/0")
