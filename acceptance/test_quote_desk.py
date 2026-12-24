# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Real sessions, versions and prices. A saved edit is never a sent decision."""

from django.test import override_settings
from playwright.sync_api import expect
from dev.returned import returned
from modules.pricing.models import Draft
from modules.procurement.models import Selection
from core.models import Job
from .browser import Browser


@override_settings(GX_MR_RATES=True)
class QuoteDesk(Browser):
    def setUp(self):
        super().setUp()
        self.uid = self.db(lambda: returned(self.people))

    def test_price_continue_on_phone_keep_originals(self):
        self.login("lin")
        p = self.p
        expect(p.get_by_role("heading", name="确定内部售价")).to_be_visible()
        self.shot("quote-initial")
        self.button("调整 B-29 售价")
        p.get_by_label("内部售价（USD）").fill("891.70")
        expect(p.locator("[data-synced]")).to_contain_text("本人编辑已同步")
        expect(p.locator("[data-estimate]")).to_contain_text("185.70")
        expect(p.locator("[data-estimate]")).to_contain_text("54.70")
        self.button("核价依据")
        expect(p.locator("dialog")).to_contain_text("USD 2.80")
        self.button("关闭")
        self.button("预览保存")
        expect(p.locator("dialog")).to_contain_text("891.70")
        self.button("返回修改")
        mobile = self.new_page(390, 844)
        self.login("lin", mobile)
        expect(mobile.get_by_label("内部售价（USD）")).to_have_value("891.70")
        self.shot("quote-resume", mobile)
        self.assertEqual(self.db(lambda: Draft.objects.count()), 2)
        self.button("预览保存", mobile)
        self.button("确认保存乙稿", mobile)
        expect(mobile.get_by_text("已保存，尚未送选", exact=True)).to_be_visible()
        self.shot("quote-saved", mobile)
        self.assertEqual(self.db(lambda: Draft.objects.count()), 3)
        self.assertFalse(
            self.db(
                lambda: Job.objects.filter(purpose="draft_review").exists() or Selection.objects.exists()
            )
        )
        self.button("预览保存")
        expect(p.locator("[role=alert]").first).to_contain_text("变化")
        self.assertEqual(self.db(lambda: Draft.objects.count()), 3)

    def test_offline_is_not_synced_and_can_retry(self):
        self.login("lin")
        p = self.p
        self.button("改重原文")
        expect(p.locator("dialog")).to_contain_text("245 kg")
        expect(p.locator("dialog")).to_contain_text("直达优先")
        self.button("关闭")
        self.button("调整 A-71 售价")
        p.route("**/api/sync", lambda route: route.abort())
        p.get_by_label("内部售价（USD）").fill("812.34")
        expect(p.locator("[data-synced]")).to_contain_text("仅此设备")
        self.shot("offline-edit")
        self.assertEqual(self.db(lambda: Draft.objects.count()), 2)
        p.unroute("**/api/sync")
        self.button("重试同步")
        expect(p.locator("[data-synced]")).to_contain_text("已同步")
        self.button("放弃本次修改")
        expect(p.locator("#price-form")).not_to_be_visible()
        p.reload()
        expect(p.get_by_role("heading", name="确定内部售价")).to_be_visible()
        self.assertEqual(self.db(lambda: Draft.objects.count()), 2)
