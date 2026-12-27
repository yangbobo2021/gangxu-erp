# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""A person resuming on a phone can check the whole sale, the authorized copy and its limits."""

from django.test import override_settings
from playwright.sync_api import expect

from dev.returned import returned
from modules.inquiry.models import Inquiry
from modules.pricing.models import Draft
from modules.procurement.models import Selection
from .test_resume_web import TwoDesks


@override_settings(GX_MR_RATES=True)
class ChoiceContext(TwoDesks):
    def test_confirm_on_a_phone_and_return_to_the_right_customer_copy(self):
        self.uid = self.db(lambda: returned(self.people))
        self.start()
        p, buyer = self.p, self.review
        p.set_viewport_size({"width": 1024, "height": 680})
        expect(p.locator(".choice-tile").first).to_contain_text("若按旧售价试算")
        self.save("B-29", "乙", "883.80")
        self.button("继续调整")
        self.save("A-71", "甲", "856.74")
        self.send("乙")
        self.accept()
        buyer.close()
        self.review = buyer = self.new_page(320, 655)
        self.login("zhou", buyer)
        self.button("预览选用乙第 2 版", buyer)
        dialog = buyer.locator("dialog")
        for note in (
            "LC-184",
            "岚川纸品",
            "245 kg",
            "B-29",
            "第 2 版",
            "每票",
            "883.80",
            "706.00",
            "177.80",
            "舱位",
            "林悦",
            "订舱",
        ):
            expect(dialog).to_contain_text(note)
        expect(dialog).not_to_contain_text("856.74")
        expect(dialog.locator(".decision-scope")).to_be_in_viewport()
        self.assertFalse(dialog.evaluate("x=>x.scrollWidth>x.clientWidth"))
        self.assertFalse(self.db(lambda: Selection.objects.exists()))
        self.shot("confirm-pick-320", buyer)
        self.button("确认内部选用", buyer)
        expect(buyer.locator(".decision-main")).to_contain_text("尚未回复客户")
        expect(buyer.locator("[data-choice=proofread]")).to_have_count(0)
        expect(p.locator("h1")).to_contain_text("已选用乙第 2 版", timeout=9000)
        self.button("校对客户版草稿")
        copy = p.locator("dialog")
        expect(copy).to_contain_text("LC-184")
        expect(copy).to_contain_text("883.80")
        for term in ("856.74", "706.00", "177.80", "内部毛利与时效取舍"):
            expect(copy).not_to_contain_text(term)
        self.shot("sales-proofread")
        selected = self.db(lambda: Draft.objects.get(picked_at__isnull=False))
        self.assertEqual(selected.snapshot["code"], "B-29")
        self.assertEqual(selected.snapshot["sale"], "883.80")
        self.assertEqual(self.db(lambda: Selection.objects.count()), 1)
        self.assertIsNone(self.db(lambda: Inquiry.objects.get(pk=self.uid).replied_at))
        self.button("关闭")
        self.button("查看选用回执", buyer)
        expect(dialog).to_contain_text("实际交回")
        expect(dialog).to_contain_text("原定")
        self.shot("picked-at", buyer)

    def test_reprice_one_while_the_other_is_saved_then_choose_a_transfer(self):
        self.uid = self.db(lambda: returned(self.people))
        self.start()
        p = self.p
        self.save("B-29", "乙", "883.80")
        self.button("继续调整")
        self.button("调整 A-71 售价")
        p.get_by_label("内部售价（USD）").fill("856.74")
        p.get_by_label("保存理由").fill("仅内部比价，采用前要落实中转是否可接受")
        progress = p.locator(".decision-status")
        expect(progress).to_contain_text("A-71 编辑中")
        expect(progress).to_contain_text("已保存 B-29 第 2 版")
        self.shot("edit-not-saved")
        self.button("预览保存")
        preview = p.locator("dialog")
        for detail in (
            "毛重 245 kg",
            "计费 245 kg",
            "每票售价",
            "868.00",
            "856.74",
            "减少 11.26",
            "供应商运价",
            "货好时间",
            "内部选用不代表客户同意",
        ):
            expect(preview).to_contain_text(detail)
        self.shot("price-change")
        self.button("确认保存甲稿")
        self.send("甲")
        self.accept()
        self.select("甲")
        expect(p.locator(".after-choice")).to_contain_text("内部选用不代表客户同意")
        self.button("校对客户版草稿")
        expect(preview).to_contain_text("林悦")
        expect(preview).to_contain_text("跟进首次回复")
        expect(preview.locator(".customer-copy")).not_to_contain_text("跟进首次回复")
        self.assertIsNone(self.db(lambda: Inquiry.objects.get(pk=self.uid).replied_at))
