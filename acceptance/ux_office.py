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
        jump = p.get_by_role("button", name="去 A-71 成本明细起草售价")
        expect(jump).to_be_visible()
        jump.press("Enter")
        expect(p.locator('[data-panel=costs][data-code="A-71"] [data-act=draft-open]')).to_be_focused()
        expect(p.locator("dialog")).not_to_be_visible()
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
        expect(seller.locator(".decision-main")).to_contain_text("不能直接改价")
        expect(seller.locator(".decision-main")).not_to_contain_text("继续调整")
        expect(seller.locator("[data-choice=edit]")).to_have_count(0)
        expect(seller.locator("[data-choice=send]")).to_have_count(1)
        self.shot("delivered-price", seller)
        self.db(lambda: clock("14:01", advance=True))
        seller.reload()
        expect(seller.locator(".decision-main")).to_contain_text("本次交回的售价稿已不可用")
        expect(seller.locator("[data-choice=edit]")).to_have_count(0)
        expect(seller.locator("[data-choice=send]")).to_have_count(0)
        seller.get_by_role("link", name="重新安排核价").click()
        expect(seller.get_by_role("button", name="委托核价与定价")).to_be_visible()

    def test_authorized_self_service_does_not_need_fake_handoff(self):
        uid = self.db(lambda: self.ticket(own=True))
        self.login("lin")
        p = self.p
        p.goto(self.live_server_url + f"/inquiries/{uid}#compare")
        self.button("关联 A-71")
        expect(p.locator("dialog pre")).not_to_be_empty()
        self.button("预览变化")
        expect(p.locator("dialog")).to_contain_text("获准查看本票成本的销售、采购和主管")
        expect(p.locator("dialog")).to_contain_text("不会发给客户或供应商")
        self.button("确认办理")
        expect(p.locator("dialog")).not_to_be_visible()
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
        self.button("待办与进度")
        expect(p.locator("dialog .my-list")).to_contain_text("林悦")
        expect(p.locator("dialog .my-list")).not_to_contain_text("有指定稿等你接手")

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
        self.button("预览送选")
        alert = "比企业门槛 USD 100.00 少 USD 0.01"
        expect(p.locator("dialog")).to_contain_text(alert)
        self.button("确认送选")
        expect(p.locator(".handoff-lead")).to_contain_text("陈岚")
        lead = self.new_page(390, 844)
        self.login("chen", lead)
        if not lead.get_by_role("button", name="接手选稿").count():
            if lead.locator("#arrival [data-later]").count():
                lead.locator("#arrival [data-later]").click()
            lead.get_by_role("button", name="待办与进度").click()
            expect(lead.locator("dialog")).to_contain_text(
                "请你接手指定稿，决定是否选用。林悦仍跟进客户"
            )
            lead.locator("dialog a").filter(has_text="LC-184").first.click()
        expect(lead.locator(".summary-draft")).to_contain_text(alert)
        self.button("接手选稿", lead)
        expect(lead.locator("dialog")).to_contain_text(alert)
        self.button("确认接手", lead)
        self.button("预览选用乙第 2 版", lead)
        expect(lead.locator("dialog")).to_contain_text(alert)
        expect(lead.locator("dialog")).to_contain_text("仅指定主管")
        self.shot("supervisor-decision", lead)
        self.button("确认内部选用", lead)
        expect(lead.locator(".handoff-lead")).to_contain_text("已选用")
        expect(lead.locator("[data-tasks] b")).to_have_text("待办 0")
        self.assertEqual(self.db(lambda: Selection.objects.count()), 1)

    def test_one_replacement_invitation_and_owner_recall(self):
        uid = self.db(lambda: self.ticket(cover=True))
        self.login("lin")
        seller = self.p
        target = self.live_server_url + f"/inquiries/{uid}"
        seller.goto(target)
        self.button("请同事临时代办")
        seller.get_by_label("代办人", exact=True).select_option(label="唐宁")
        seller.get_by_label("请谁核价", exact=True).select_option(label="周明")
        self.confirm()
        temp = self.new_page(390, 844)
        self.login("tang", temp)
        temp.goto(target)
        self.button("接下代办", temp)
        self.confirm(temp)
        expect(temp.locator("body")).not_to_contain_text("采购总成本")
        self.button("替林悦请周明核价", temp)
        self.confirm(temp)
        expect(temp.locator("[data-cover]")).to_contain_text("已提请")
        self.shot("scoped-seat", temp)
        seller.goto(target)
        self.button("返岗接回")
        self.confirm()
        expect(seller.locator("[data-cover]")).not_to_be_visible()
        seller.goto(target + "#compare")
        self.button("收回核价委托")
        self.confirm()
        self.assertEqual(self.db(lambda: RateHelp.objects.get().job.state), "returned")
        expect(seller.locator("body")).to_contain_text("未正式交回")

    @override_settings(GX_MR_RATES=True)
    def test_reuse_is_private_and_only_after_own_preview(self):
        from modules.procurement.models import Method
        from dev.returned import letter

        uid = self.db(lambda: returned(self.people))
        self.login("lin")
        p = self.p
        p.goto(self.live_server_url + f"/inquiries/{uid}#compare")
        self.button("设置我的分工建议")
        p.get_by_label("毛重上限（kg，可留空）").fill("330")
        self.button("预览变化")
        expect(p.locator("dialog")).to_contain_text("330")
        self.assertFalse(self.db(lambda: Method.objects.exists()))
        self.button("确认办理")
        expect(p.locator("dialog")).not_to_be_visible()
        self.button("停用分工建议")
        self.confirm()
        self.assertFalse(self.db(lambda: Method.objects.get().enabled))

        def follow():
            when = clock("12:10", 24)
            act(
                self.people["su"],
                "intake.import",
                dict(
                    message=letter("Re: LC-184", "LC-184 请告诉我报价进度，谢谢。", when),
                    received_at=when,
                    reason="仅核实是否催进度",
                ),
            )
            return next(r for r in read(self.people["lin"], "intake") if r["inquiry"] == uid)["id"]

        demand = self.db(follow)
        p.goto(self.live_server_url + "/inbox/" + demand)
        self.button("核实仅催进度")
        expect(p.locator("dialog")).to_contain_text("请告诉我报价进度")
        self.button("确认办理")
        expect(p.locator("dialog")).not_to_be_visible()
        self.assertEqual(
            self.db(
                lambda: sum(1 for r in read(self.people["lin"], "compare", object=uid) if r["checked"])
            ),
            2,
        )
