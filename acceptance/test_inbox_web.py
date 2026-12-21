# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Actual idle inbox → human review → mobile handoff, without a model or a second database."""

from playwright.sync_api import expect

from dev.scenario import act
from modules.inquiry.models import Inquiry
from modules.mailroom.models import Arrival
from runtime import intake
from .browser import Browser
from .test_adopt import pair, Timeline
from .test_channel import message


class InboxWeb(Browser):
    def receive(self, folder):
        def import_letters():
            intake.configure("SHA-A", enabled=True, model=False)
            intake.collect("SHA-A", folder)

        self.db(import_letters)
        self.assertFalse(self.db(lambda: Inquiry.objects.filter(team_id="SHA-A").exists()))

    def approve(self, page=None):
        p = page or self.p
        before = p.locator("#work").get_attribute("data-version")
        self.button("确认办理", p)
        expect(p.locator("#sheet")).not_to_be_visible()
        expect(p.locator("#work")).not_to_have_attribute("data-version", before)

    def test_offline_human_review_replay_and_mobile_handover(self):
        folder = pair()
        self.receive(Timeline(folder.items[0]))
        self.login("su")
        p = self.p
        expect(p.locator(".in-diff")).to_contain_text("等客户澄清")
        expect(p.locator(".in-warning")).to_contain_text("模型已关闭")
        expect(p.locator(".in-route")).to_contain_text("林悦")
        for i, quote in enumerate(("120 kg", "125 kg")):
            p.locator(".in-quote").nth(i).click()
            expect(p.locator("#in-highlight")).to_have_text(quote)
        self.shot("inbox-conflict")
        self.button("退回 120 kg")
        p.get_by_label("办理依据", exact=True).fill("装箱单与原文冲突，向客户核对")
        self.button("预览变化")
        self.approve()
        p.get_by_label("品名", exact=True).fill("纸质笔记本（纸品）")
        p.get_by_label("核对依据", exact=True).fill("核实品名，等待重量更正")
        self.button("保存部分核对")
        self.approve()
        self.db(lambda: intake.collect("SHA-A", folder))
        p.reload()
        expect(p.get_by_label("品名", exact=True)).to_have_value("纸质笔记本（纸品）")
        expect(p.locator(".in-diff")).to_contain_text("已有补件")
        p.get_by_label("客户要求", exact=True).fill("直达优先")
        p.get_by_label("核对依据", exact=True).fill("核对补件和货好时刻")
        self.button("预览登记")
        expect(p.locator(".in-inline")).to_contain_text("尚未确认")
        self.button("选用有值项")
        self.button("预览登记")
        expect(p.locator(".in-preview")).to_contain_text("125 kg")
        self.button("返回编辑")
        expect(p.get_by_label("核对依据", exact=True)).to_have_value("核对补件和货好时刻")
        self.button("预览登记")
        self.assertFalse(self.db(lambda: Inquiry.objects.filter(team_id="SHA-A").exists()))
        expect(p.locator(".in-preview")).to_be_visible()
        self.shot("inbox-before-registration")
        self.approve()
        expect(p.locator(".in-times")).to_contain_text("待接 林悦")
        phone = self.new_page(390, 844)
        self.login("lin", phone)
        self.button("待我接手", phone)
        phone.locator(".in-ticket").click()
        self.button("接手", phone)
        phone.get_by_label("办理依据", exact=True).fill("同事已完成核对，按原期限办理")
        self.button("预览变化", phone)
        self.approve(phone)
        self.button("记录", phone)
        expect(phone.locator(".in-times")).to_contain_text("主责 林悦")
        expect(phone.locator(".in-mobile-log")).to_contain_text("纸质笔记本（纸品）")
        self.shot("inbox-handoff", phone)
        phone.get_by_role("link", name="打开询价", exact=True).click()
        expect(phone.locator("#work")).to_contain_text("125 kg")
        phone.get_by_role("link", name="查看收件与人工核对").click()
        expect(phone.locator("#work")).to_contain_text("LC-184")
        q = self.db(lambda: Inquiry.objects.get(team_id="SHA-A"))
        self.assertEqual((q.owner_id, q.pending_id, q.gross_kg), (self.people["lin"].pk, None, 125))
        self.assertEqual(self.db(Arrival.objects.count), 2)

    def test_mixed_mail_and_old_login_after_suspension(self):
        restricted = message("混合账单", "跟单及账单 USD 19951，签收单待确认。")
        self.receive(Timeline(pair().items[0], restricted))
        self.login("su")
        p = self.p
        expect(p.locator("#inbox")).not_to_contain_text("19951")
        old_url = p.get_by_role("link", name="下载原信").get_attribute("href")
        self.assertEqual(p.request.get(self.live_server_url + old_url).status, 200)
        finance = self.new_page(360, 800)
        self.login("xu", finance)
        finance.locator(".in-ticket").click()
        expect(finance.locator(".in-original")).to_contain_text("19951")
        self.shot("inbox-restricted", finance)
        bill = finance.get_by_role("link", name="下载原信").get_attribute("href")
        self.assertNotEqual(p.request.get(self.live_server_url + bill).status, 200)
        owner, lead = self.people["su"], self.people["chen"]
        self.db(
            lambda: act(lead, "team.suspend", dict(member=owner.id, substitute=lead.id, reason="离岗"))
        )
        self.button("刷新")
        expect(p.locator("#login")).to_be_visible()
        self.assertNotEqual(p.request.get(self.live_server_url + old_url).status, 200)
        expect(p.locator("body")).not_to_contain_text("LC-184")

    def test_suspected_copy_and_private_pdf_from_the_regular_inbox(self):
        from .test_custody import pdf, forward

        packing = pdf("Cargo details 84 kg")
        original = message("CT-725", "请核实运输和到仓安排。", parts=[packing])
        copy = forward(original, "请复核一下。", "Fw: CT-725", attachment=packing, quote="请核实运输")
        private = message("CT-725", "请一并查看附件。", parts=[pdf("Account Statement - 7971.20")])
        self.receive(Timeline(original, copy, private))
        self.login("su")
        p = self.p
        expect(p.locator(".in-ticket")).to_have_count(1)
        expect(p.locator("body")).not_to_contain_text("7971.20")
        self.button("02 疑似转发")
        self.button("对照原信")
        expect(p.locator(".in-original")).to_contain_text("到仓安排")
        self.button("02 疑似转发")
        self.button("同一来件")
        p.get_by_label("办理依据", exact=True).fill("对照原文及附件，仅转发原要求")
        self.button("预览变化")
        self.approve()
        self.button("01 首封")
        expect(p.locator(".in-mails")).to_contain_text("到达轨迹 2 次")
        expect(p.locator(".in-review")).to_contain_text("隔离")
        self.shot("inbox-copy")
        finance = self.new_page(390, 844)
        self.login("xu", finance)
        finance.locator(".in-ticket").click()
        expect(finance.locator(".in-mails")).to_contain_text("7971.20")
        self.assertEqual(self.db(Arrival.objects.count), 3)

    def test_selecting_the_same_item_cannot_erase_work_with_a_delayed_response(self):
        self.receive(pair())
        self.login("su")
        p = self.p
        pending = []
        p.route("**/api/inbox", lambda route: pending.append(route), times=1)
        p.locator(".in-ticket.current").click()
        # Reloading the same selection must not leave an outstanding replace-in-place request.
        expected = "核实原文，暂未提交"
        p.get_by_label("核对依据", exact=True).fill(expected)
        p.get_by_label("采用毛重", exact=True).check()
        if pending:
            with p.expect_response("**/api/inbox"):
                pending[0].continue_()
            expect(p.locator(".in-ticket.current")).to_be_enabled()
        expect(p.get_by_label("核对依据", exact=True)).to_have_value(expected, timeout=800)
        expect(p.get_by_label("采用毛重", exact=True)).to_be_checked()

    def test_weight_contradiction_shows_both_sources_and_keeps_the_form_unregistered(self):
        from .test_custody import pdf
        from .test_adopt import FIRST

        body = FIRST.replace("120 kg", "102 kg").replace("下周二", "2026-12-29 09:00 ")
        self.receive(
            Timeline(message("收件 TS-251", body, parts=[pdf("PACKING LIST | NET WEIGHT 110 kg")]))
        )
        self.login("su")
        p = self.p
        expect(p.locator(".in-issues")).to_contain_text("净重 110 kg")
        expect(p.locator(".in-issues")).to_contain_text("大于毛重 102 kg")
        expect(p.locator(".in-issues")).to_contain_text("第 1 页")
        expect(p.get_by_label("毛重", exact=True)).to_have_value("")
        for name, value in [
            ("毛重", "102"),
            ("品名", "纸质笔记本"),
            ("客户要求", "直达优先"),
            ("核对依据", "尝试用有矛盾的正文登记"),
        ]:
            p.get_by_label(name, exact=True).fill(value)
        self.button("选用有值项")
        self.button("预览登记")
        expect(p.locator(".in-inline")).to_contain_text("净重 110 kg")
        self.shot("inbox-inconsistent-weights")
        self.assertFalse(self.db(lambda: Inquiry.objects.filter(team_id="SHA-A").exists()))
