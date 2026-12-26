# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Read the current decision and follow its consequences in the real browser."""

from django.test import override_settings
from playwright.sync_api import expect

from dev.returned import office, returned
from modules.inquiry.models import Demand, Inquiry
from .browser import Browser
from .three_desk_probe import Inbox


@override_settings(GX_MR_RATES=True)
class DecisionEntry(Browser):
    def receive(self):
        office(self.people)
        self.unrelated = list(Inquiry.objects.values())
        self.assertEqual([q["team_id"] for q in self.unrelated], ["SHA-B"])
        self.box = Inbox()
        self.box.deliver(
            "12:10", "询价 LC-184", "PVG 到 FRA。印刷品，8 箱，毛重 118 kg。机场到机场，直达优先。", True
        )
        self.box.deliver("12:11", "询价 LC-185", "请核对 LC-185，3 箱纸品，40 kg。")
        return list(Demand.objects.order_by("reference").values("reference", "job_id", "job__version"))

    def test_read_before_deciding_and_keep_audit_secondary(self):
        before = self.db(self.receive)
        self.login("su")
        p = self.p
        lead = p.locator(".in-next")
        self.shot("duty-desktop")
        for word in ("毛重", "计费", "118 kg", "125 kg", "正文", "weights.txt", "复查", "不发信"):
            self.assertIn(word, lead.inner_text())
        for word in ("UID", "SHA-256", "原件指纹", "模型已关闭", "请从原件手办"):
            self.assertNotIn(word, p.locator("#work").inner_text())
        expect(lead.get_by_role("button", name="约定复查")).to_be_in_viewport()
        self.button("约定复查")
        reason = p.get_by_label("办理依据", exact=True)
        self.assertIn("毛重", reason.input_value())
        reason.fill("等客户确认重量，先不登记")
        self.button("预览变化")
        expect(p.locator("dialog")).to_contain_text("等客户确认重量")
        self.button("返回编辑")
        expect(reason).to_have_value("等客户确认重量，先不登记")
        self.button("取消")
        p.get_by_text("查看收件记录", exact=True).click()
        expect(p.get_by_text("SHA-256", exact=False).first).to_be_visible()
        p.locator(".in-ticket").filter(has_text="LC-185").click()
        expect(lead).not_to_contain_text("125 kg")
        self.assertNotIn("冲突", lead.inner_text())
        self.assertEqual(
            before,
            self.db(
                lambda: list(
                    Demand.objects.order_by("reference").values("reference", "job_id", "job__version")
                )
            ),
        )
        self.assertEqual(self.db(lambda: list(Inquiry.objects.values())), self.unrelated)

    def test_phone_wait_and_recheck_against_the_current_letter(self):
        self.db(self.receive)
        p = self.p
        p.set_viewport_size({"width": 390, "height": 844})
        self.login("su")
        p.locator(".in-ticket").filter(has_text="LC-184").click()
        self.shot("duty-phone")
        lead = p.locator(".in-next")
        self.assertIn("118 kg", lead.inner_text())
        expect(lead.get_by_role("button", name="约定复查")).to_be_in_viewport()
        self.button("约定复查")
        self.confirm()
        expect(lead).to_contain_text("已安排")
        expect(p.locator("#in-receipt")).to_contain_text("回执")
        self.assertEqual(self.db(lambda: list(Inquiry.objects.values())), self.unrelated)
        self.db(
            lambda: self.box.deliver("12:13", "Re: LC-184", "确认 LC-184 毛重 123 kg，体积 1.6 m³。")
        )
        expect(lead).to_contain_text("123 kg", timeout=15000)
        expect(p.locator("#in-receipt")).not_to_contain_text("保留待核")
        expect(lead).to_contain_text("货好时间")
        self.assertNotIn("已安排复查", lead.inner_text())
        self.shot("duty-update")
        self.button("核对登记内容")
        expect(p.get_by_label("毛重", exact=True)).to_have_value("123")
        expect(p.locator("#in-edit input:checked")).to_have_count(0)
        self.button("从原文选择品名")
        expect(p.locator("dialog")).not_to_contain_text("3 箱纸品")
        self.shot("duty-original-phrases")
        self.button("印刷品")
        expect(p.get_by_label("品名", exact=True)).to_have_value("印刷品")
        expect(p.get_by_label("品名依据", exact=True).locator("option:checked")).to_contain_text("01")
        expect(p.get_by_label("毛重依据", exact=True).locator("option:checked")).to_contain_text("02")
        expect(p.locator("[name=reuse]")).not_to_be_checked()
        self.button("从原文选择客户要求")
        self.button("直达优先")
        expect(p.get_by_label("客户要求", exact=True)).to_have_value("直达优先")
        expect(p.locator("[name=use_gross_kg]")).not_to_be_checked()
        self.shot("duty-fields")
        self.assertEqual(self.db(lambda: list(Inquiry.objects.values())), self.unrelated)

    def test_buyer_waits_for_owner_without_an_unreadable_original(self):
        def change():
            uid = returned(self.people)
            Inbox().deliver("12:21", "更正 LC-184", "请把 LC-184 毛重更正为 257 kg。")
            return uid

        uid = self.db(change)
        self.login("zhou")
        path = self.live_server_url + "/inquiries/" + str(uid)
        self.p.goto(path)
        hold = self.p.locator(".hold").first
        expect(hold).to_contain_text("林悦")
        self.shot("wait-buyer")
        self.assertEqual(hold.get_by_role("button", name="核对来件").count(), 0)
        self.assertIn("等待", hold.inner_text())
        self.assertNotIn("257 kg", self.p.locator("#work").inner_text())
        owner = self.new_page()
        self.login("lin", owner)
        owner.goto(path)
        owner.get_by_role("link", name="核实这次来件").click()
        expect(owner.locator(".in-next")).to_contain_text("257 kg")
        self.shot("change-owner", owner)
        self.assertEqual(self.db(lambda: Inquiry.objects.get(pk=uid).gross_kg), 245)
