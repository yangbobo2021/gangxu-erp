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
