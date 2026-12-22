# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""One web origin with distinct sessions. Check business rows separately from rendered state."""

from playwright.sync_api import expect

from dev.scenario import clock
from modules.inquiry.models import Inquiry
from modules.procurement.models import RateHelp
from runtime import intake
from .browser import Browser
from .test_adopt import pair
from .test_mr_evidence import receive, finish_identity


class OneDesk(Browser):
    def prepare(self):
        intake.configure("SHA-A", enabled=True, model=False)
        uid = receive(self.people, pair())
        finish_identity(self.people, uid)
        return uid

    def test_help_and_contact_have_independent_owners(self):
        uid = self.db(self.prepare)
        p = self.p
        self.login("lin")
        p.goto(self.live_server_url + "/inquiries/" + uid + "#compare")
        self.button("请同事核价")
        p.locator("select[name=to]").select_option(str(self.people["zhou"].id))
        p.locator("input[name=due_at]").fill(clock("18:00", 26).strftime("%Y-%m-%dT%H:%M"))
        p.locator("dialog input[name=reason]").fill("复核本票已有运价")
        self.button("预览变化")
        expect(p.locator("dialog")).to_contain_text("不得联系供应商")
        self.assertFalse(self.db(lambda: RateHelp.objects.exists()))
        self.button("确认办理")
        expect(p.locator(".help-row")).to_contain_text("待接")
        buyer = self.new_page(390, 844)
        self.login("zhou", buyer)
        self.button("我的助理", buyer)
        buyer.locator(".duty-item").filter(has_text="核对已有运价").get_by_role("link").click()
        self.button("接手核价", buyer)
        buyer.locator("dialog input[name=reason]").fill("本人接手")
        self.confirm(buyer)
        expect(buyer.locator(".help-row")).to_contain_text("已接手")
        self.shot("mobile-help", buyer)
        self.assertEqual(
            self.db(lambda: (RateHelp.objects.get().job.owner_id, Inquiry.objects.get(pk=uid).owner_id)),
            (self.people["zhou"].id, self.people["lin"].id),
        )
        self.button("交回核价结果", buyer)
        buyer.locator("dialog input[name=reason]").fill("尚未关联原件")
        self.button("预览变化", buyer)
        expect(buyer.locator("dialog .error")).to_contain_text("缺少当前有效方案")

    def test_choose_scope_of_verification_before_registering(self):
        def collect():
            intake.configure("SHA-A", enabled=True, model=False)
            intake.collect("SHA-A", pair())

        self.db(collect)
        self.login("su")
        p = self.p
        p.locator("#in-edit input[name=cargo]").fill("纸质笔记本")
        p.locator("#in-edit input[name=preference]").fill("直达优先")
        self.button("选用有值项")
        same = p.locator("input[name=reuse]")
        expect(same).not_to_be_checked()
        same.check()
        p.locator("#in-edit textarea").fill("核对补件和原文")
        self.button("预览登记")
        expect(p.locator(".in-reuse")).to_contain_text("125 kg")
        expect(p.locator(".in-reuse")).to_contain_text("中转限制")
        self.button("确认办理")
        expect(p.locator("#in-receipt")).to_contain_text("回执")
        self.assertEqual(
            self.db(lambda: set(Inquiry.objects.get(team_id="SHA-A").checks)),
            {"route", "service", "cargo", "boxes", "gross_kg", "volume_cbm", "ready_at"},
        )

    def test_arrival_requires_the_original_and_respects_takeover(self):
        from core.models import Run
        from runtime.assistance import work_once
        from .doubles import Reply
        from .test_adopt import Timeline
        from .test_mr_runs import answer

        def collect():
            intake.configure("SHA-A", enabled=True, model=False)
            intake.collect("SHA-A", Timeline(pair().items[0]))

        self.db(collect)
        p = self.p
        self.login("su")
        p.locator(".in-ticket").click()
        self.button("我的助理")
        expect(p.locator(".duty-item").first).to_contain_text("LC-184")
        for n in [1, 2]:
            p.locator("#work-ask textarea").fill("打开有分歧的原文，谁在跟？")
            self.button("提问")
            top = p.locator(".turn").first
            expect(top).to_have_attribute("data-state", "queued")
            if n == 1:
                p.locator("#in-edit textarea").fill("人工先改")
            self.assertTrue(self.db(lambda: work_once(Reply(answer("open evidence", "owner")))))
            expect(top).to_have_attribute("data-state", "ready")
            if n == 1:
                expect(p.locator("#in-edit textarea")).to_have_value("人工先改")
                self.assertFalse(self.db(lambda: Run.objects.get().landing))
                expect(top).to_contain_text("尚未定位")
                p.reload()
                self.button("我的助理")
                expect(p.locator(".duty-item").first).to_contain_text("LC-184")
            else:
                expect(top).to_contain_text("已核对页面")
                expect(p.locator(".primary-source")).to_have_count(2)
                expect(p.locator(".primary-source").last).to_contain_text("125 kg")
                expect(top).to_contain_text("苏禾")
                self.assertTrue(self.db(lambda: Run.objects.latest("created").landing))
                self.shot("originals-and-assistant")

    def test_my_grant_and_revocation_from_same_phone(self):
        self.db(lambda: intake.configure("SHA-A", enabled=True, model=True))
        p = self.new_page(390, 844)
        self.login("su", p)
        self.button("我的助理", p)
        self.button("限时委托", p)
        p.locator("input[name=until]").fill(clock("18:00", 26).strftime("%Y-%m-%dT%H:%M"))
        p.locator("dialog textarea").fill("只读我的普通来件")
        self.confirm(p)
        self.button("撤销委托", p)
        p.locator("dialog textarea").fill("改由本人处理")
        self.confirm(p)
        expect(p.locator(".grant")).to_contain_text("未生效")
        self.shot("grant-closed", p)

    def test_render_and_reopen_explicit_named_rate_for_current_actor(self):
        from dev.journey import drafted
        from runtime.assistance import work_once
        from .doubles import Reply
        from .test_mr_scope import QUESTION, PLAN

        uid, _ = self.db(lambda: drafted(self.people))
        for role in ("lin", "zhou", "su"):
            p = self.new_page(390 if role == "zhou" else 1520, 900)
            self.login(role, p)
            p.goto(self.live_server_url + "/inquiries/" + uid)
            self.button("询价助手", p)
            p.locator("#ask textarea").fill(QUESTION)
            self.button("提问", p)
            expect(p.locator(".turn")).to_have_attribute("data-state", "queued")
            if role == "su":
                # A tool cannot name an offer outside the provided catalogue.
                self.assertTrue(self.db(lambda: work_once(Reply(PLAN))))
                expect(p.locator(".turn")).to_have_attribute("data-state", "failed")
                for text in ("627.60", "Birch", "B-29", "562.50"):
                    self.assertNotIn(text, p.locator("body").inner_text())
                p.locator("#ask textarea").fill(QUESTION)
                self.button("提问", p)
                expect(p.locator(".turn").last).to_have_attribute("data-state", "queued")
            proposal = PLAN if role != "su" else {"goals": PLAN["goals"], "tab": "summary"}
            self.assertTrue(self.db(lambda: work_once(Reply(proposal))))
            expect(p.locator(".turn").last).to_contain_text("页面已核对")
            if role == "su":
                for text in ("627.60", "Birch", "B-29", "562.50"):
                    self.assertNotIn(text, p.locator("body").inner_text())
                continue
            expect(p.locator(".offer[data-code]")).to_have_count(1)
            expect(p.locator(".offer[data-code]")).to_have_attribute("data-code", "B-29")
            expect(p.locator(".turn")).to_contain_text("627.60")
            expect(p.locator(".turn")).not_to_contain_text("562.50")
            if role == "zhou":
                expect(p.locator(".writing")).to_have_count(0)
                expect(p.locator(".turn")).to_contain_text("销售")
            else:
                expect(p.locator(".writing [name=sale]")).to_have_value("868.00")
                p.locator(".writing [name=sale]").fill("891.70")
                p.locator("[data-act=sync]").click()
                expect(p.locator(".writing .sync-state")).to_contain_text("已同步")
                other = self.new_page(390, 844)
                self.login(role, other)
                other.goto(self.live_server_url + "/inquiries/" + uid + "#compare")
                expect(other.locator(".offer[data-code]")).to_have_count(1)
                expect(other.locator(".writing [name=sale]")).to_have_value("891.70")

    def test_completed_help_is_not_current_after_amendment(self):
        from dev.journey import offered, make_drafts, row
        from dev.scenario import act, attach
        from .test_adopt import edit

        def setup():
            uid, _ = offered(self.people)
            seller, buyer = self.people["lin"], self.people["zhou"]
            pk = act(
                seller,
                "buy.request",
                edit(row(seller, uid), to=buyer.id, due_at=clock("14:30").isoformat()),
            )["object"]

            def respond(decision, version):
                act(
                    buyer,
                    "buy.respond",
                    dict(id=pk, version=version, decision=decision, reason="核对两家报价"),
                )

            respond("accept", 1)
            make_drafts(self.people, uid)
            respond("return", 2)
            return uid

        uid = self.db(setup)
        self.login("lin")
        p = self.p
        p.goto(self.live_server_url + "/inquiries/" + uid + "#compare")
        expect(p.locator(".help-row")).to_contain_text("已交回")
        expect(p.locator(".help-row")).not_to_contain_text("历史协助")
        self.db(lambda: clock("11:30", advance=True))
        self.db(lambda: attach(self.people["lin"], uid, 10))
        p.reload()
        expect(p.locator(".help-row")).to_contain_text("历史协助")
        expect(p.locator(".help-row")).to_contain_text("627.60")
