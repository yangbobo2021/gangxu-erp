# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""An earlier delivery for one supplier must not hide new work for another."""

from django.test import override_settings
from playwright.sync_api import expect

from acceptance.test_mr_pricing import associate
from acceptance.test_resume_web import TwoDesks
from core.models import Workspace
from dev.journey import row
from dev.returned import returned, edit, read
from dev.scenario import act, clock
from modules.procurement.models import RateHelp


@override_settings(GX_MR_RATES=True)
class AnotherRound(TwoDesks):
    def setUp(self):
        super().setUp()
        self.lin, self.buyer = self.people["lin"], self.people["zhou"]
        self.uid = self.db(lambda: returned(self.people))
        self.db(self.relink)
        self.start()

    def detach_first(self):
        rate = next(r for r in read(self.buyer, "compare", object=self.uid) if r["code"] == "A-71")
        act(
            self.buyer,
            "mail.unlink",
            dict(id=rate["link"], version=rate["link_version"], reason="复核甲的原件"),
        )

    def relink(self):
        self.detach_first()
        associate(self.buyer, self.uid, "A")

    def fresh_check(self):
        def start():
            act(
                self.lin,
                "buy.request",
                edit(
                    row(self.lin, self.uid),
                    "原件版本变化，请重新核对",
                    to=self.buyer.pk,
                    due_at=clock("12:42", 24).isoformat(),
                ),
            )

        self.db(start)
        self.review.goto(self.compare)
        self.reply("接手核价")

    def test_recover_one_removed_offer_while_other_delivery_remains_current(self):
        self.fresh_check()
        self.db(self.detach_first)
        self.review.reload()
        expect(self.review.locator(".handoff")).to_contain_text("待关联 A-71")
        self.reply("说明原因并退回", "甲的依据需重新归入本票")
        self.p.reload()
        expect(self.p.locator(".decision-main")).to_contain_text("甲的依据需重新归入本票")
        expect(self.p.locator(".decision-status")).to_contain_text("上次 · 周明")
        self.shot("resume-partial-previous")
        self.p.get_by_role("link", name="重新安排核价").click()
        self.ask_rates()
        self.review.reload()
        self.reply("接手核价")
        self.button("关联待核原件", self.review)
        self.review.locator("dialog [name=filename]").select_option("MR-A.eml")
        self.review.locator("dialog input[name=reason]").fill("补充复核甲原件")
        self.confirm(self.review)
        self.check("A-71")
        self.reply("交回核价结果")
        self.p.goto(self.live_server_url)
        expect(self.p.locator(".choice-tile")).to_have_count(2)
        self.assertEqual(self.db(lambda: RateHelp.objects.filter(job__state="done").count()), 3)
        self.assertEqual(self.db(lambda: RateHelp.objects.filter(job__state="returned").count()), 1)

    def test_new_invitation_outranks_a_synced_edit_on_reload(self):
        self.button("调整 B-29 售价")
        self.p.get_by_label("内部售价（USD）").fill("872.56")
        expect(self.p.locator("[data-synced]")).to_contain_text("已同步")

        def desk():
            return Workspace.objects.values().get(actor=self.lin)

        private = self.db(desk)
        self.fresh_check()
        expect(self.p.locator("h1")).to_contain_text("周明负责核价", timeout=9000)
        expect(self.p.locator(".decision-main")).to_contain_text("12:42")
        self.button("查看最新进度")
        for _ in range(2):
            expect(self.p.locator("h1")).to_contain_text("周明负责核价")
            expect(self.p.locator(".decision-main")).to_contain_text("12:42")
            expect(self.p.get_by_role("link", name="办理核价协助")).to_be_visible()
            expect(self.p.get_by_role("button", name="预览保存")).to_have_count(0)
            self.assertEqual(self.db(desk), private)
            self.p.reload()
        self.reply("说明原因并退回", "请再确认甲费用")
        self.p.reload()
        expect(self.p.get_by_label("内部售价（USD）")).to_have_value("872.56")
        expect(self.p.locator(".decision-main")).to_contain_text("请再确认甲费用")
