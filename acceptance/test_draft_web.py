# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from playwright.sync_api import expect

from dev.journey import offered, row
from dev.scenario import act
from .browser import Browser


class DraftWeb(Browser):
    def test_write_and_read_draft(self):
        def prepare():
            from modules.mailroom.models import Link

            uid, _ = offered(self.people)
            evidence = Link.objects.get(inquiry=uid, document__filename="08-rate-B.eml")
            act(
                self.people["zhou"],
                "buy.check",
                {
                    "id": uid,
                    "version": row(self.people["lin"], uid)["version"],
                    "link": str(evidence.id),
                    "reason": "按乙原件核价",
                },
            )

        self.db(prepare)
        self.login("lin")
        p = self.p
        p.locator(".record").filter(has_text="LC-184").click()
        self.button("采购比选")
        p.locator(".offer[data-code='B-29']").click()
        self.button("起草报价")
        p.locator("[name=sale]").fill("868")
        p.locator("[name=valid_before]").fill("2026-12-15T16:00")
        p.get_by_label("办理原因").fill("核对内部草稿")
        self.confirm()
        expect(p.locator(".drafts")).to_contain_text("240.40")
        expect(p.locator(".customer-copy")).not_to_contain_text("627.60")
        self.shot("q14-draft")
        self.button("查看回执")
        expect(p.locator("dialog")).to_contain_text("林悦")
