# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""A parked form may be older than BOTH the draft and a private work-in-progress."""

from django.test import override_settings
from playwright.sync_api import expect

from core.models import Event, Job, Workspace
from dev.returned import returned
from modules.pricing.models import Draft
from modules.procurement.models import Selection
from .test_resume_web import ReviewOffice


@override_settings(GX_MR_RATES=True)
class DeviceEdits(ReviewOffice):
    logins = ("lin",)

    def setUp(self):
        super().setUp()
        self.uid = self.db(lambda: returned(self.people))
        self.login("lin")
        self.compare = self.live_server_url + "/inquiries/" + self.uid + "#compare"
        self.reason = "控制毛利，采用本轮乙的交期"

    def mobile(self):
        p = self.new_page(390, 844)
        self.login("lin", p)
        return p

    def rapid(self, phone):
        self.button("调整 B-29 售价", phone)
        phone.get_by_label("内部售价（USD）").fill("853.71")
        phone.get_by_label("保存理由").fill(self.reason)
        expect(phone.locator("[data-synced]")).to_contain_text("本人编辑已同步")
        current = self.db(lambda: Workspace.objects.get(actor=self.people["lin"]).view["working"])
        self.assertEqual((current["sale"], current["reason"]), ("853.71", self.reason))

    def test_last_price_and_reason_continue_on_other_device_before_save(self):
        self.rapid(self.p)
        self.assertEqual(self.db(lambda: Draft.objects.count()), 2)
        phone = self.mobile()
        expect(phone.get_by_label("内部售价（USD）")).to_have_value("853.71")
        expect(phone.get_by_label("保存理由")).to_have_value(self.reason)
        self.shot("resume-latest-edit", phone)
        self.button("预览保存", phone)
        expect(phone.locator("dialog")).to_contain_text(self.reason)
        self.button("确认保存乙稿", phone)
        expect(phone.locator("dialog")).not_to_be_visible()

        def verify():
            d = Draft.objects.get(sequence=2)
            e = Event.objects.get(kind="draft", object=str(d.pk))
            self.assertEqual(
                (d.snapshot["sale"], d.snapshot["code"], e.reason), ("853.71", "B-29", self.reason)
            )
            self.assertFalse(
                Selection.objects.exists() or Job.objects.filter(purpose="draft_review").exists()
            )

        self.db(verify)

    def ordinary(self, page, amount):
        page.goto(self.compare)
        page.locator('.offer[data-code="B-29"]').click()
        self.button("起草报价", page)
        page.locator("dialog [name=sale]").fill(amount)
        page.locator("dialog [name=valid_before]").fill("2026-12-26T12:00")
        page.locator("dialog [name=reason]").fill("普通比选页独立编辑")

    def conflict(self, after):
        self.ordinary(self.p, "879.45")
        if after:
            self.button("预览变化")
            expect(self.p.get_by_role("button", name="确认办理")).to_be_visible()
        self.rapid(self.mobile())
        phase = "commit" if after else "preview"
        with self.p.expect_response("**/api/actions/draft.save/" + phase) as request:
            self.button("确认办理" if after else "预览变化")
        if not after and request.value.status == 200:
            # If an old preview ever slips through, also record the actual effect on the ledger.
            self.button("确认办理")
            expect(self.p.locator("dialog")).not_to_be_visible()
            self.assertEqual(
                self.db(lambda: [d.snapshot["sale"] for d in Draft.objects.filter(sequence=2)]),
                [],
            )
        self.assertEqual(request.value.status, 409)
        dialog = self.p.locator("dialog")
        expect(dialog.locator(".error")).to_contain_text("变化")
        self.assertEqual(self.db(lambda: Draft.objects.count()), 2)
        self.shot("resume-stale-" + phase)
        with self.p.context.expect_page() as new:
            dialog.get_by_role("link", name="在新页核对最新内容").click()
        expect(new.value.locator(".writing input[name=sale]")).to_have_value("853.71")
        expect(new.value.locator(".writing input[name=reason]")).to_have_value(self.reason)
        new.value.close()
        if after:
            self.button("返回修改")
        expect(dialog.locator("[name=sale]")).to_have_value("879.45")
        self.assertEqual(self.db(lambda: Event.objects.filter(kind="draft").count()), 2)

    def test_inline_editor_can_save_after_own_resync_but_a_parked_dialog_cannot(self):
        self.rapid(self.p)
        other = self.mobile()
        self.ordinary(other, "869.32")
        self.p.goto(self.compare)
        fields = self.p.locator(".writing")
        expect(fields.get_by_label("办理原因")).to_have_value(self.reason)
        fields.locator("[name=sale]").fill("854.10")
        self.button("同步手改")
        expect(fields.locator(".sync-state")).to_contain_text("已同步")
        other.locator("dialog").get_by_role("button", name="预览变化").click()
        expect(other.locator("dialog .error")).to_contain_text("变化")
        expect(other.locator("dialog [name=sale]")).to_have_value("869.32")
        self.confirm()
        expect(self.p.locator(".drafts")).to_contain_text("854.10")
        self.assertEqual(self.db(lambda: Draft.objects.get(sequence=2).snapshot["sale"]), "854.10")

    def test_ordinary_editor_changed_before_preview(self):
        self.conflict(False)

    def test_ordinary_editor_changed_between_preview_and_confirmation(self):
        self.conflict(True)

    def test_another_formal_version_without_private_sync_also_invalidates_window(self):
        self.ordinary(self.p, "879.45")
        other = self.mobile()
        self.ordinary(other, "887.25")
        self.confirm(other)
        with self.p.expect_response("**/api/actions/draft.save/preview") as request:
            self.button("预览变化")
        self.assertEqual(request.value.status, 409)
        self.assertEqual(self.db(lambda: Draft.objects.get(sequence=2).snapshot["sale"]), "887.25")
