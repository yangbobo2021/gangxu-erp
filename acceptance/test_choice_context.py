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
        compare = p.get_by_text("看其他核价 · 仅供对照")
        compare.click()
        expect(p.locator(".omitted[open]")).to_contain_text("A-71")
        self.accept()
        expect(p.locator(".omitted[open]")).to_contain_text("A-71")
        expect(compare).to_be_focused()
        self.shot("waiting-with-comparison")
        buyer.close()
        self.review = buyer = self.new_page(320, 655)
        self.login("zhou", buyer)
        expect(buyer.locator(".handoff-lead")).to_contain_text("你无需查联系记录或回复客户")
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
        expect(dialog.locator(".sheet-more")).to_be_visible()
        self.shot("confirm-pick-320", buyer)
        dialog.get_by_role("button", name="确认内部选用").focus()
        dialog.press("End")
        expect(dialog.locator(".sheet-more")).to_be_hidden()
        self.button("确认内部选用", buyer)
        expect(buyer.locator(".decision-main")).to_contain_text("若尚未回复客户")
        expect(buyer.locator(".handoff-lead")).to_contain_text("未登记首次回复")
        expect(buyer.locator(".handoff-lead")).to_contain_text("本次练习已完成")
        expect(buyer.locator(".handoff-lead")).to_contain_text("你无需回复客户")
        expect(buyer.locator(".decision-status")).not_to_contain_text("请先查联系记录")
        expect(buyer.locator(".handoff-lead")).not_to_contain_text("请先核对联系记录")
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

    def test_same_sale_selects_the_right_original_and_keeps_contact_open(self):
        self.uid = self.db(lambda: returned(self.people))
        self.start()
        p, buyer = self.p, self.review
        self.save("A-71", "甲", "825.18")
        self.button("继续调整")
        self.save("B-29", "乙", "825.18")
        self.button("送选甲第 2 版")
        dialog = p.locator("dialog")
        expect(dialog).to_contain_text("有内部选用权限")
        expect(dialog).to_contain_text("对客主责仍为林悦")
        self.shot("who-can-choose")
        p.get_by_label("给选用人的说明", exact=True).fill("经济方案仅供内部判断")
        self.button("预览送选")
        for detail in ("客户原话", "直达优先", "内部选用不代表客户同意", "B-29", "多 73.50", "快 2 天"):
            expect(dialog).to_contain_text(detail)
        expect(dialog).not_to_contain_text("全程直飞有据")
        self.shot("compare-before-send")
        self.button("确认送选")
        expect(buyer.locator(".handoff-instruction")).to_contain_text("多 73.50", timeout=9000)
        expect(buyer.locator(".handoff-instruction")).to_contain_text("经济方案仅供内部判断")
        self.accept()
        self.select("甲")
        p.reload()
        self.button("校对客户版草稿")
        copy = dialog.locator(".customer-copy")
        for text in ("USD 825.18", "需要中转", "预计运输 4 天", "计费重 245 kg"):
            expect(copy).to_contain_text(text)
        for text in ("632.50", "706.00", "预计运输 2 天", "经济方案仅供内部判断"):
            expect(copy).not_to_contain_text(text)
        expect(dialog.get_by_role("link", name="查我方首次回复记录")).to_be_visible()
        expect(dialog).to_contain_text("不要联系真实客户")
        expect(dialog).not_to_contain_text("请按公司渠道联系客户")
        expect(copy).not_to_contain_text("演练")
        self.shot("same-price-different-transit")
        self.button("返回本票")
        expect(dialog).not_to_be_visible()
        expect(p.locator(".handoff-lead")).to_contain_text("本次练习已完成")
        expect(p.locator(".handoff-lead")).to_contain_text("正式业务")
        expect(p.locator(".decision-status")).to_contain_text("若尚未回复客户")
        expect(p.locator(".decision-status")).to_contain_text("未登记首次回复")
        expect(p.locator(".handoff-lead")).to_contain_text("保留未登记")
        expect(p.locator(".status-steps")).not_to_contain_text("待首次回复")
        expect(p.locator(".decision-due")).to_contain_text("正式业务")
        expect(p.locator(".decision-due")).to_contain_text("林悦")
        expect(buyer.locator(".status-steps")).not_to_contain_text("待首次回复")
        expect(p.locator(".after-choice")).to_contain_text("不要联系真实客户")
        expect(p.locator(".after-choice")).to_contain_text("由林悦核对客户原件和选用版本")
        self.shot("customer-reply-open")
        p.locator(".after-choice").get_by_role("link", name="查我方首次回复记录").click()
        expect(p.locator(".reply-check")).to_contain_text("未登记首次回复")
        expect(p.locator(".reply-check")).to_contain_text("内部选用已完成")
        self.shot("from-selected-to-reply")
        self.assertEqual(self.db(lambda: Selection.objects.count()), 1)
        self.assertEqual(
            self.db(lambda: Draft.objects.get(picked_at__isnull=False).snapshot["code"]), "A-71"
        )
        self.assertIsNone(self.db(lambda: Inquiry.objects.get(pk=self.uid).replied_at))
