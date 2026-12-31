# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Use different actual sessions. New work reaches an idle view without replacing the edit."""

from django.test import override_settings
from playwright.sync_api import expect
from dev.journey import row
from dev.returned import returned, edit
from dev.scenario import act, clock
from modules.procurement.models import OfficeTerms
from .test_work_methods import grant
from .browser import Browser


@override_settings(GX_MR_RATES=True)
class PersonalWork(Browser):
    def test_changed_letter_retires_only_this_confirmation_and_keeps_local_notes(self):
        from .three_desk_probe import ThreeDesks
        from modules.inquiry.models import Inquiry

        self.db(lambda: ThreeDesks.prepare(self))
        self.db(
            lambda: self.box.deliver(
                "12:12", "Re: LC-184", "确认 LC-184 毛重 125 kg，体积 1.3 m³，2026-12-29 09:00 货好。"
            )
        )
        p = self.p
        self.login("su")
        p.locator(".in-ticket").filter(has_text="LC-184").click()
        p.get_by_label("品名", exact=True).fill("纸质笔记本")
        p.get_by_label("客户要求", exact=True).fill("直达优先")
        self.button("选用有值项")
        note = "暂按本票第二封的澄清，待核。"
        p.get_by_label("核对依据", exact=True).fill(note)
        self.button("预览登记")
        dialog = p.locator("dialog")
        expect(dialog).to_contain_text("125 kg")
        confirm = dialog.get_by_role("button", name="确认办理")
        expect(confirm).to_be_visible()
        self.db(lambda: self.box.deliver("12:13", "补充 LC-185", "LC-185 等待客户提供尺寸。"))
        expect(p.locator("#in-new")).to_be_visible(timeout=13000)
        expect(confirm).to_be_visible()
        self.db(lambda: self.box.deliver("12:14", "更正 LC-184", "LC-184 实际毛重为 245 kg。"))
        expect(confirm).not_to_be_visible(timeout=13000)
        expect(dialog).to_contain_text("本票有新资料")
        self.shot("hold-changed-letter")
        self.button("核对新资料")
        expect(p.locator(".in-mails")).to_contain_text("245 kg")
        expect(p.locator(".in-refresh")).to_contain_text(note)
        expect(p.locator("#in-edit input:checked")).to_have_count(0)
        self.assertFalse(self.db(lambda: Inquiry.objects.filter(team_id="SHA-A").exists()))

    def test_approval_arrives_in_inbox_and_old_receiver_can_leave(self):
        def start():
            uid = returned(self.people)
            grant(self.people["chen"], "decide_draft")
            OfficeTerms.objects.create(
                team=self.people["chen"].team, threshold="100", supervisor=self.people["chen"]
            )
            return uid

        uid = self.db(start)
        self.login("chen")
        p = self.p
        p.goto(self.live_server_url + "/inbox/")
        search = p.get_by_label("查找来件")
        search.fill("保留我的输入")
        buyer = self.new_page(390, 844)
        self.login("zhou", buyer)
        expect(buyer.locator(".decision-main")).to_be_visible()
        seller = self.people["lin"]

        def forward():
            from dev.returned import read

            link = next(r["link"] for r in read(seller, "compare", object=uid) if r["code"] == "B-29")
            body = edit(row(seller, uid), "核实时效", link=link)
            d = act(seller, "draft.save", body | dict(sale="805.99", valid_before=clock("16:00", 27)))
            act(
                seller,
                "draft.submit",
                body
                | dict(
                    to=self.people["chen"].pk,
                    draft=d["object"],
                    draft_version=d["version"],
                    due_at=clock("12:50", 24),
                ),
            )

        self.db(forward)
        alert = p.locator("#arrival a")
        expect(alert).to_contain_text("LC-184", timeout=9500)
        expect(alert).to_contain_text("接手")
        expect(search).to_have_value("保留我的输入")
        self.shot("waiting-on-inbox")
        expect(buyer.locator("[data-access-ended]")).to_be_visible(timeout=9000)
        expect(buyer.locator("body")).not_to_contain_text("706.00")
        buyer.reload()
        expect(buyer.locator("[data-access-ended]")).to_be_visible()
        self.shot("prior-seat", buyer)
        self.button("待办与进度")
        expect(p.locator("dialog")).to_contain_text("待我处理")
        p.locator("dialog a").filter(has_text="LC-184").first.click()
        expect(p.locator(".decision-main")).to_contain_text("805.99")

    def test_only_the_seller_keeps_the_outstanding_customer_deadline(self):
        def selected():
            from dev.returned import read

            uid = returned(self.people)
            seller, buyer = self.people["lin"], self.people["zhou"]
            link = next(r["link"] for r in read(seller, "compare", object=uid) if r["code"] == "B-29")
            data = edit(row(seller, uid), "内部报价，未联系客户", link=link)
            draft = act(seller, "draft.save", data | dict(sale="827", valid_before=clock("15:00", 27)))
            data.update(draft=draft["object"], draft_version=draft["version"])
            job = act(seller, "draft.submit", data | dict(to=buyer.pk, due_at=clock("12:52", 24)))
            accept = act(
                buyer,
                "draft.respond",
                dict(id=job["object"], version=job["version"], decision="accept", reason="只核指定稿"),
            )
            act(buyer, "buy.select", data | dict(review=job["object"], review_version=accept["version"]))
            return uid

        uid = self.db(selected)
        self.login("lin")
        page = self.p
        self.button("待办与进度")
        current = page.locator(".my-list a").filter(has_text="LC-184")
        expect(current).to_have_count(1)
        expect(current).to_contain_text("已内部选用，仍需跟进首次实质回复")
        expect(current).to_contain_text("林悦")
        expect(current).to_have_attribute("href", f"/decisions/{uid}")
        current.click()
        expect(page.locator(".decision-status")).to_contain_text("未登记首次回复")
        self.db(lambda: clock("15:00", 24, advance=True))
        self.button("待办与进度")
        expect(current).to_contain_text("已到期")
        expect(current).not_to_contain_text("再看进度")
        expect(current).not_to_contain_text("检查进度")
        self.shot("open-after-selection")
        other = self.new_page(390, 844)
        self.login("zhou", other)
        self.button("待办与进度", other)
        expect(other.locator(".my-list")).to_contain_text("待我处理 0")
        expect(other.locator(".my-list")).to_contain_text("已内部选用，未发给客户")
        expect(other.locator(".my-list")).to_contain_text("对客负责人 · 林悦")
        self.assert_clean()

    def test_reload_keeps_the_first_letter_after_handover(self):
        from .three_desk_probe import ThreeDesks

        self.db(lambda: ThreeDesks.prepare(self))
        self.db(
            lambda: self.box.deliver(
                "12:12", "Re: LC-184", "确认 LC-184 毛重 125 kg，体积 1.3 m³，2026-12-29 09:00 货好。"
            )
        )
        self.login("su")
        p = self.p
        expect(p.locator(".in-mails")).to_contain_text("125 kg")
        original = p.locator("#inbox").get_attribute("data-current")
        p.get_by_label("品名", exact=True).fill("纸质笔记本")
        p.get_by_label("客户要求", exact=True).fill("直达优先")
        self.button("选用有值项")
        p.get_by_label("核对依据", exact=True).fill("按客户第二封的澄清提交登记。")
        self.button("预览登记")
        self.button("确认办理")
        expect(p.locator(".in-times")).to_contain_text("待接 林悦")
        sales = self.new_page()
        self.login("lin", sales)
        sales.goto(self.live_server_url + "/inbox/")
        sales.locator(".in-ticket").filter(has_text="LC-184").click()
        expect(sales.locator(".in-next")).not_to_contain_text("还需核对 0 项")
        self.button("接手", sales)
        sales.locator("dialog textarea").fill("核对客户要求并跟进报价")
        self.confirm(sales)
        expect(sales.locator(".in-times")).to_contain_text("主责 林悦")
        p.reload()
        expect(p.locator("#inbox")).to_have_attribute("data-current", original)
        expect(p.locator(".in-next")).to_contain_text("林悦")
        expect(p.locator(".in-mails")).to_contain_text("125 kg")
        expect(p.locator("#in-edit")).not_to_be_visible()
        self.shot("same-letter-readonly")
        p.locator(".in-ticket").filter(has_text="LC-185").click()
        expect(p.locator(".in-mails")).to_contain_text("60 kg")
        p.go_back()
        expect(p.locator("#inbox")).to_have_attribute("data-current", original)

    def test_stale_reminder_is_retired_on_refusal_before_the_page_poll(self):
        from .three_desk_probe import ThreeDesks
        from core.models import Receipt

        self.db(lambda: ThreeDesks.prepare(self))
        self.login("su")
        p = self.p
        self.button("约定复查")
        p.locator("dialog textarea").fill("等待客户确认实际重量")
        self.button("预览变化")
        held = []
        p.route("**/api/actions/intake.wait/commit", held.append)
        with p.expect_request("**/api/actions/intake.wait/commit"):
            self.button("确认办理")
        self.db(lambda: self.box.deliver("12:12", "Re: LC-184", "LC-184 实际毛重 125 kg。"))
        with p.expect_response("**/api/actions/intake.wait/commit") as sent:
            held[0].continue_()
        self.assertEqual(sent.value.status, 409)
        expect(p.get_by_role("button", name="确认办理")).not_to_be_visible()
        expect(p.locator("dialog")).to_contain_text("本次未设置提醒")
        self.shot("stale-reminder-retired")
        self.button("核对新资料")
        expect(p.locator(".in-mails")).to_contain_text("125 kg")
        self.assertFalse(self.db(lambda: Receipt.objects.filter(action="intake.wait").exists()))
