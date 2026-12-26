# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Two role sessions. Drive recovery with the controls a user actually gets."""

from pathlib import Path
import secrets

from django.test import override_settings
from playwright.sync_api import expect, sync_playwright

from core.models import Event, Job
from dev.returned import returned
from dev.scenario import seed
from modules.inquiry.models import Demand, Inquiry
from modules.procurement.models import RateHelp, Selection
from . import test_quote_handoff
from .browser import Browser
from .test_mr_pricing import associate
from .test_resume_rates import detach


class ReviewOffice(Browser):
    """Keep the entire office and issue fresh logins per test to participating staff."""

    logins = ("lin", "zhou")

    def setUp(self):
        self.pins = {key: secrets.token_urlsafe(8) for key in self.logins}
        self.people = seed(self.pins)
        self.pw = sync_playwright().start()
        self.addCleanup(self.pw.stop)
        self.browser = self.pw.chromium.launch(
            channel="chrome" if Path("/Applications/Google Chrome.app").exists() else None
        )
        self.addCleanup(self.browser.close)
        self.errors = []
        self.p = self.new_page()
        self.addCleanup(self.assert_clean)


class TwoDesks(ReviewOffice):
    save = test_quote_handoff.DecisionHandoff.save
    send = test_quote_handoff.DecisionHandoff.send
    accept = test_quote_handoff.DecisionHandoff.accept

    def start(self):
        self.login("lin")
        self.review = self.new_page(390, 844)
        self.login("zhou", self.review)
        self.compare = self.live_server_url + "/inquiries/" + self.uid + "#compare"

    def ask_rates(self):
        self.button("请同事核价")
        self.p.locator("dialog select[name=to]").select_option(str(self.people["zhou"].pk))
        self.p.locator("dialog input[name=due_at]").fill("2026-12-24T12:45")
        self.p.locator("dialog input[name=reason]").fill("请补齐本票当前范围")
        self.confirm()
        expect(self.p.locator(".handoff")).to_contain_text("待接")

    def reply(self, label, why="按原件核对"):
        self.button(label, self.review)
        self.review.locator("dialog input[name=reason]").fill(why)
        self.confirm(self.review)

    def check(self, code):
        self.review.locator('.offer[data-code="' + code + '"]').click()
        self.reply("确认核价")

    def select(self, label):
        self.button("预览选用" + label + "第 2 版", self.review)
        self.button("确认内部选用", self.review)
        expect(self.review.locator("h1")).to_contain_text("已选用" + label)
        expect(self.p.locator("h1")).to_contain_text("已选用" + label, timeout=9000)


@override_settings(GX_MR_RATES=True)
class RateContinuation(TwoDesks):
    def test_partial_release_reinvite_and_deliver_then_pick(self):
        def office():
            uid = returned(self.people)
            detach(self.people, uid)
            for k in "AC":
                associate(self.people["zhou"], uid, k)
            return (
                uid,
                Demand.objects.values().get(reference="LC-185"),
                Inquiry.objects.values().get(pk=uid),
            )

        self.uid, neighbor, customer = self.db(office)
        self.start()
        seller, buyer = self.p, self.review
        seller.goto(self.compare)
        self.ask_rates()
        buyer.goto(self.compare)
        self.reply("接手核价")
        expect(buyer.locator(".handoff")).to_contain_text("待关联 B-29")
        self.check("A-71")
        expect(buyer.locator(".handoff")).to_contain_text("已核 1/2")
        expect(buyer.locator(".handoff")).to_contain_text("服务范围不同")
        expect(buyer.get_by_role("button", name="交回核价结果")).to_have_count(0)
        self.shot("resume-missing-offer", buyer)
        seller.reload()
        expect(seller.locator(".handoff")).to_contain_text("已核 1/2")
        self.reply("说明原因并退回", "乙的原件需要再核对")
        seller.reload()
        expect(seller.locator(".handoff")).to_contain_text("乙的原件需要再核对")
        self.ask_rates()
        buyer.reload()
        self.reply("接手核价")
        self.button("关联待核原件", buyer)
        buyer.locator("dialog select[name=filename]").select_option("MR-B.eml")
        buyer.locator("dialog input[name=reason]").fill("核对乙原件")
        self.confirm(buyer)
        self.check("B-29")
        expect(buyer.locator(".handoff")).to_contain_text("已核 2/2")
        self.button("交回核价结果", buyer)
        buyer.locator("dialog input[name=reason]").fill("甲按本人原核价复核，补齐乙")
        self.button("预览变化", buyer)
        expect(buyer.locator("dialog")).to_contain_text("复核本人原回执")
        self.shot("resume-checks-confirm", buyer)
        self.button("确认办理", buyer)
        expect(buyer.locator("dialog")).not_to_be_visible()
        buyer.goto(self.live_server_url)
        seller.goto(self.live_server_url)
        self.save("A-71", "甲", "862.80")
        self.send("甲")
        self.accept()
        self.select("甲")

        def verify():
            self.assertEqual(Demand.objects.values().get(reference="LC-185"), neighbor)
            self.assertEqual(Inquiry.objects.values().get(pk=self.uid), customer)
            self.assertEqual(RateHelp.objects.filter(job__state="returned").count(), 1)
            self.assertFalse(
                Job.objects.filter(
                    purpose__in=["rates", "draft_review"], state__in=["accepted", "offered"]
                ).exists()
            )
            self.assertEqual(Selection.objects.get().facts["code"], "A-71")
            self.assertEqual(Event.objects.filter(kind="rate_check").count(), 6)

        self.db(verify)
