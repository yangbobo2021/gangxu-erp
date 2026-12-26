# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Do not lose pending work behind the previous handback, even on a parked tab."""

from django.test import override_settings
from playwright.sync_api import expect

from dev.journey import row
from dev.returned import edit, letter, read, returned
from dev.scenario import act, clock, intake
from modules.inquiry.models import Demand
from modules.pricing.models import Draft
from .test_resume_rates import detach
from .test_resume_web import TwoDesks


@override_settings(GX_MR_RATES=True)
class WorkQueue(TwoDesks):
    def setUp(self):
        super().setUp()
        self.uid = self.db(lambda: returned(self.people))
        self.lin, self.buyer = self.people["lin"], self.people["zhou"]
        self.start()

    def invite(self, uid):
        return act(
            self.lin,
            "buy.request",
            edit(
                row(self.lin, uid), "复核这一票", to=self.buyer.pk, due_at=clock("12:25", 24).isoformat()
            ),
        )

    def second(self):
        details = intake() | dict(
            reference="LC-186",
            source="另一份独立询价",
            received_at=clock("12:00", 24).isoformat(),
            due_at=clock("15:00", 24).isoformat(),
            ready_at=clock("09:00", 29).isoformat(),
        )
        uid = act(self.people["su"], "inquiry.register", details)["object"]
        act(self.lin, "inquiry.accept", edit(row(self.lin, uid), "本次只接新票"))
        self.invite(uid)
        return uid

    def test_new_invitation_on_another_ticket_at_rest_reload_and_login(self):
        buyer = self.review
        expect(buyer.locator("h1")).to_contain_text("核价已交回")
        before = self.db(lambda: row(self.lin, self.uid))
        uid = self.db(self.second)

        def visible(page):
            link = page.get_by_role("link").filter(has_text="LC-186")
            expect(link).to_have_count(1, timeout=9000)
            expect(link).to_contain_text("待我接手核价")
            expect(link).to_contain_text("12:25")
            expect(link).to_have_attribute("href", "/inquiries/" + uid + "#compare")
            return link

        visible(buyer)
        self.shot("resume-queue-new", buyer)
        buyer.reload()
        visible(buyer)
        new = self.new_page(1280, 850)
        self.login("zhou", new)
        visible(new).click()
        expect(new.locator("#work")).to_have_attribute("data-inquiry", uid)
        self.button("退回请求", new)
        new.locator("dialog [name=reason]").fill("请先核实新票的客户资料")
        self.confirm(new)
        expect(buyer.get_by_role("link").filter(has_text="LC-186")).to_have_count(0, timeout=9000)
        self.assertEqual(self.db(lambda: row(self.lin, self.uid)), before)
        self.assertFalse(self.db(lambda: read(self.buyer, "work")))

    def test_new_round_on_same_inquiry_outranks_previous_delivery(self):
        def repeat():
            detach(self.people, self.uid)
            self.invite(self.uid)

        self.db(repeat)
        buyer = self.review
        expect(buyer.locator("h1")).to_contain_text("待我接手核价", timeout=9000)
        expect(buyer.locator("body")).not_to_contain_text("当前无需你处理")
        expect(buyer.locator("body")).to_contain_text("12:25")
        self.shot("resume-queue-same", buyer)
        buyer.get_by_role("link", name="办理核价协助").click()
        self.reply("接手核价")
        expect(self.p.locator(".decision-main")).to_contain_text("周明负责核价", timeout=9000)
        expect(self.p.locator(".decision-main")).not_to_contain_text("重新安排核价")
        self.reply("说明原因并退回", "尚无确认范围")
        expect(self.p.locator(".decision-main")).to_contain_text("尚无确认范围", timeout=9000)
        self.assertEqual(self.db(lambda: Demand.objects.filter(reference="LC-185").count()), 1)

    def test_new_pending_document_does_not_erase_parked_edit_or_claim_it_is_usable(self):
        seller = self.p
        self.button("调整 B-29 售价")
        seller.get_by_label("内部售价（USD）").fill("847.22")
        expect(seller.locator("[data-synced]")).to_contain_text("已同步")

        def arrive():
            at = clock("12:14", 24, advance=True)
            raw = letter("更正 LC-184", "LC-184 毛重更正为 257 kg。", at)
            act(
                self.people["su"],
                "intake.import",
                dict(message=raw, received_at=at.isoformat(), reason="收到更正"),
            )

        self.db(arrive)
        expect(seller.locator(".decision-status")).to_contain_text("客户要求待核", timeout=9000)
        expect(seller.locator(".decision-main")).to_contain_text("257 kg")
        expect(seller.get_by_label("内部售价（USD）")).to_have_value("847.22")
        expect(seller.get_by_role("button", name="预览保存")).to_have_count(0)
        self.assertEqual(self.db(lambda: Draft.objects.count()), 2)
