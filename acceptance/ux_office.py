# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Exercise the distinct decisions. Exact delivery and qualification live on the server."""

from playwright.sync_api import expect
from django.test import override_settings
from dev.journey import opening, row
from dev.returned import edit, returned, read
from dev.scenario import clock, act, attach
from modules.procurement.models import OfficeTerms, RateHelp, Selection
from .browser import Browser
from .test_work_methods import grant


class Office(Browser):
    def ticket(self, *, full=False, own=False, cover=False):
        lin, zhou = self.people["lin"], self.people["zhou"]
        uid, _ = opening(self.people)
        clock("11:20", advance=True)
        OfficeTerms.objects.create(team=lin.team, self_buy=own, full_price=full)
        if own:
            grant(lin, "self_buy")
        if cover:
            grant(self.people["tang"], "ask_for")
        if full:
            grant(zhou, "price_for")
            grant(self.people["chen"], "decide_draft")
            for k in (7, 8, 9):
                attach(zhou, uid, k)
            q = row(lin, uid)
            req = act(
                lin,
                "buy.request",
                edit(q, "请核价并制定一份内部售价", to=zhou.id, due_at=clock("12:05")),
            )
            act(
                zhou,
                "buy.respond",
                dict(id=req["object"], version=1, decision="accept", reason="准备售价和依据"),
            )
            for r in read(zhou, "compare", object=uid):
                if r["eligible"]:
                    act(zhou, "buy.check", edit(q, "核定成本", link=r["link"]))
        return uid

    def draft(self, label):
        p = self.p
        self.button(label)
        p.locator("dialog [name=sale]").fill("863.04")
        p.locator("dialog [name=valid_before]").fill(clock("14:00").isoformat()[:16])
        p.locator("dialog [name=reason]").fill("按现有成本和时效定价")
        self.confirm()

    def test_complete_price_has_its_own_draft_version(self):
        uid = self.db(lambda: self.ticket(full=True))
        self.login("zhou")
        p = self.p
        p.goto(self.live_server_url + f"/inquiries/{uid}#compare")
        expect(p.locator(".handoff")).to_contain_text("内部售价")
        expect(p.locator("[data-act=help][data-id=return]")).to_have_count(0)
        self.draft("起草受托售价")
        self.button("带回核价与售价")
        self.button("交回核价结果")
        expect(p.locator("dialog")).to_contain_text("863.04")
        self.button("预览变化")
        expect(p.locator("dialog")).to_contain_text("863.04")
        self.button("确认办理")
        expect(p.locator("dialog")).not_to_be_visible()
        delivered = self.db(lambda: RateHelp.objects.get().scope["delivered"])
        self.assertEqual(delivered["sale"], "863.04")
        seller = self.new_page(390, 844)
        self.login("lin", seller)
        expect(seller.locator(".decision-main")).to_contain_text("863.04")
        expect(seller.locator("[data-choice=edit]")).to_have_count(0)
        expect(seller.locator("[data-choice=send]")).to_have_count(1)
        self.shot("delivered-price", seller)

    def test_authorized_self_service_does_not_need_fake_handoff(self):
        uid = self.db(lambda: self.ticket(own=True))
        self.login("lin")
        p = self.p
        p.goto(self.live_server_url + f"/inquiries/{uid}#compare")
        self.button("关联 A-71")
        self.confirm()
        self.button("确认核价")
        self.confirm()
        expect(p.get_by_text("选用方案", exact=True)).not_to_be_visible()
        self.draft("起草报价")
        self.button("选用此稿")
        p.locator("dialog [name=reason]").fill("按企业授权选用本稿")
        self.confirm()
        self.assertEqual(self.db(lambda: Selection.objects.count()), 1)
        self.assertFalse(self.db(lambda: RateHelp.objects.exists()))
        self.shot("self-selection")

    @override_settings(GX_MR_RATES=True)
    def test_under_threshold_only_lists_supervisor(self):
        seller, supervisor = self.people["lin"], self.people["chen"]

        def setup():
            uid = returned(self.people)
            grant(supervisor, "decide_draft")
            OfficeTerms.objects.create(team=seller.team, threshold="100", supervisor=supervisor)
            r = next(r for r in read(seller, "compare", object=uid) if r["code"] == "B-29")
            act(
                seller,
                "draft.save",
                edit(
                    row(seller, uid),
                    "保留可行利润",
                    link=r["link"],
                    sale="805.99",
                    valid_before=clock("16:00", 27),
                ),
            )

        self.db(setup)
        self.login("lin")
        p = self.p
        p.locator("button[data-choice=send]").click()
        expect(p.locator("dialog")).to_contain_text("低于")
        expect(p.locator("dialog [name=to] option")).to_have_text(["陈岚"])
        self.shot("under-threshold")
