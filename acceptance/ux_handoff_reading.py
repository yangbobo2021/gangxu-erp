# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Replay the two missed clicks at the pointer's original position. Never submit by typing."""

from django.test import override_settings
from playwright.sync_api import expect

from core.models import Receipt
from dev.returned import returned
from modules.procurement.models import Selection
from . import ux_proof_decision
from .test_resume_web import TwoDesks


@override_settings(GX_MR_RATES=True)
class HandoffReading(TwoDesks):
    prepare = ux_proof_decision.ProofDecision.prepare

    def position(self, p, label):
        button = p.get_by_role("button", name=label, exact=True)
        button.scroll_into_view_if_needed()
        expect(button).to_be_in_viewport(ratio=0.97)
        box = button.bounding_box()
        return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2

    def test_fresh_work_is_not_a_second_live_instruction_on_an_open_record(self):
        self.prepare()
        p = self.p
        p.goto(self.compare.split("#")[0])
        card = p.locator(".case-scope")
        expect(card).to_contain_text("周明正在核价")
        source = p.locator(".review-record")
        source.locator("summary").first.click()
        for code in ("A-71", "B-29"):
            self.check(code)
        self.reply("交回核价结果")
        expect(p.locator("#arrival")).to_contain_text("核价已交回", timeout=12000)
        expect(p.locator("[data-live-note]")).to_contain_text("本票进度已变化", timeout=12000)
        expect(source).to_have_attribute("open", "")
        expect(card).to_contain_text("上次查看")
        expect(card.locator("h2")).not_to_have_text("周明正在核价")
        self.shot("previous-version-labeled")
        self.button("核对最新进度")
        expect(card).to_contain_text("核价已交回")
        expect(card).not_to_contain_text("上次查看")

    def test_pasting_purchase_terms_keeps_the_same_preview_target(self):
        self.prepare("AB")
        p = self.review
        p.set_viewport_size(dict(width=1440, height=900))
        for code in ("A-71", "B-29"):
            self.check(code)
        self.button("交回核价结果", p)
        position = self.position(p, "预览变化")
        self.shot("before-long-return", p)
        count = self.db(lambda: Receipt.objects.count())
        text = "仅核对本批适用范围，不承诺班期、舱位或对客报价。" * 9
        why = p.get_by_label("办理原因", exact=True)
        why.fill(text)
        expect(p.locator(".reason-full")).to_have_text(text)
        self.shot("after-long-return", p)
        p.mouse.click(*position)
        expect(p.get_by_role("button", name="确认办理")).to_be_visible()
        expect(p.get_by_role("dialog")).to_contain_text(text)
        self.assertEqual(self.db(lambda: Receipt.objects.count()), count)

    def test_long_price_reason_keeps_preview_still_and_personal_goal_separate(self):
        self.uid = self.db(lambda: returned(self.people))
        self.start()
        p = self.p
        p.set_viewport_size(dict(width=1366, height=768))
        self.button("调整 B-29 售价")
        p.get_by_label("内部售价（USD）").fill("835")
        expect(p.locator("[data-synced]")).to_contain_text("已同步")
        position = self.position(p, "预览保存")
        self.shot("before-long-price")
        text = "本次拟价希望保留约 15% 毛利。" + "只核对本批货量，班期、舱位仍需另行确认。" * 8
        p.get_by_label("保存理由").fill(text)
        expect(p.locator("[data-synced]")).to_contain_text("已同步")
        self.shot("after-long-price")
        p.mouse.click(*position)
        expect(p.get_by_role("button", name="确认保存乙稿")).to_be_visible()
        expect(p.get_by_role("dialog")).to_contain_text(text)
        self.button("确认保存乙稿")
        self.send("乙")
        self.accept()
        review = self.review.locator(".decision-main")
        expect(review).to_contain_text("拟价理由")
        expect(review).to_contain_text("未设置企业毛利门槛")
        review.locator("summary").filter(has_text="拟价理由").click()
        expect(review.get_by_text(text, exact=True)).to_be_visible()
        expect(review.get_by_text("这是拟价人的说明", exact=False)).to_be_visible()
        self.assertFalse(self.db(lambda: Selection.objects.exists()))
        self.shot("price-and-policy", self.review)
