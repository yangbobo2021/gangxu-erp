# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""An earlier delivery for one supplier must not hide new work for another."""

from dataclasses import replace
from django.test import TestCase, override_settings
from playwright.sync_api import expect

from acceptance.test_mr_pricing import associate
from acceptance.test_resume_web import TwoDesks
from core.access import principal
from core.models import Event, Workspace
from dev.journey import row
from dev.returned import returned, edit, read
from dev.scenario import act, clock, seed
from modules.pricing.models import Draft
from modules.procurement.models import RateHelp, Selection
from runtime import cowork, workspace


@override_settings(GX_MR_RATES=True)
class AnotherRound(TwoDesks):
    def setUp(self):
        super().setUp()
        self.lin, self.buyer = self.people["lin"], self.people["zhou"]
        self.uid = self.db(lambda: returned(self.people))
        self.db(self.relink)
        self.start()

    def detach_first(self):
        rate = next(r for r in read(self.buyer, "compare", object=self.uid) if r["code"] == "A-71")
        act(
            self.buyer,
            "mail.unlink",
            dict(id=rate["link"], version=rate["link_version"], reason="复核甲的原件"),
        )

    def relink(self):
        self.detach_first()
        associate(self.buyer, self.uid, "A")

    def fresh_check(self):
        def start():
            act(
                self.lin,
                "buy.request",
                edit(
                    row(self.lin, self.uid),
                    "原件版本变化，请重新核对",
                    to=self.buyer.pk,
                    due_at=clock("12:42", 24).isoformat(),
                ),
            )

        self.db(start)
        self.review.goto(self.compare)
        self.reply("接手核价")

    def test_recover_one_removed_offer_while_other_delivery_remains_current(self):
        reason = "乙的交期不变，保留本人的让价空间"
        self.button("调整 B-29 售价")
        self.p.get_by_label("内部售价（USD）").fill("931.40")
        self.p.get_by_label("保存理由").fill(reason)
        expect(self.p.locator("[data-synced]")).to_contain_text("本人编辑已同步")
        self.fresh_check()
        self.db(self.detach_first)
        self.review.reload()
        expect(self.review.locator(".handoff")).to_contain_text("待关联 A-71")
        self.reply("说明原因并退回", "甲的依据需重新归入本票")
        self.p.reload()
        expect(self.p.locator(".decision-main")).to_contain_text("甲的依据需重新归入本票")
        expect(self.p.locator(".decision-status")).to_contain_text("上次 · 周明")
        self.shot("resume-partial-previous")
        self.p.get_by_role("link", name="重新安排核价").click()
        self.ask_rates()
        self.review.reload()
        self.reply("接手核价")
        self.button("关联待核原件", self.review)
        self.review.locator("dialog [name=filename]").select_option("MR-A.eml")
        self.review.locator("dialog input[name=reason]").fill("补充复核甲原件")
        self.confirm(self.review)
        self.check("A-71")
        self.reply("交回核价结果")
        self.p.goto(self.live_server_url)
        expect(self.p.locator(".choice-tile")).to_have_count(2)
        self.assertEqual(self.db(lambda: RateHelp.objects.filter(job__state="done").count()), 3)
        self.assertEqual(self.db(lambda: RateHelp.objects.filter(job__state="returned").count()), 1)

        self.review.goto(self.live_server_url)
        expect(self.review.locator("h1")).to_contain_text("核价已交回")
        expect(self.review.locator("body")).not_to_contain_text(reason)
        expect(self.review.locator("body")).not_to_contain_text("931.40")
        self.p.close()
        self.p = self.new_page(390, 844)
        self.login("lin")
        prior = self.p.get_by_role("region", name="上次私人输入")
        expect(prior).to_contain_text("B-29")
        expect(prior).to_contain_text("931.40")
        expect(prior).to_contain_text(reason)
        expect(self.p.locator(".choice-tile").filter(has_text="B-29")).to_contain_text("868.00")
        expect(self.p.locator("#price-form")).to_have_count(0)
        self.shot("resume-private-compare")
        self.button("取回售价和理由")
        expect(self.p.get_by_label("内部售价（USD）")).to_have_value("931.40")
        expect(self.p.get_by_label("保存理由")).to_have_value(reason)
        cutoff = self.p.get_by_label("内部有效截止")
        expect(cutoff).to_have_value("")
        cutoff.fill("2026-12-26T12:00")
        self.button("预览保存")
        expect(self.p.locator("dialog")).to_contain_text("225.40")
        self.assertEqual(self.db(lambda: Draft.objects.count()), 2)
        self.button("确认保存乙稿")
        expect(self.p.get_by_text("已保存，尚未送选", exact=True)).to_be_visible()
        self.p.reload()
        expect(self.p.get_by_text("已保存，尚未送选", exact=True)).to_be_visible()
        expect(prior).to_have_count(0)
        self.send("乙")
        self.accept()
        self.select("乙")
        self.shot("resume-private-selection")

        def result():
            d = Draft.objects.get(sequence=2)
            self.assertEqual((d.snapshot["sale"], d.snapshot["code"]), ("931.40", "B-29"))
            events = Event.objects.filter(kind="draft", object=str(d.pk)).order_by("version")
            self.assertEqual(
                list(events.values_list("receipt__action", "actor_id")),
                [("draft.save", self.lin.pk), ("buy.select", self.buyer.pk)],
            )
            self.assertEqual(events.first().reason, reason)
            self.assertEqual(Selection.objects.get().link, d.link)
            self.assertIsNotNone(d.picked_at)

        self.db(result)
        self.assert_clean()

    def test_new_invitation_outranks_a_synced_edit_on_reload(self):
        self.button("调整 B-29 售价")
        self.p.get_by_label("内部售价（USD）").fill("872.56")
        expect(self.p.locator("[data-synced]")).to_contain_text("已同步")

        def desk():
            return Workspace.objects.values().get(actor=self.lin)

        private = self.db(desk)
        self.fresh_check()
        expect(self.p.locator("h1")).to_contain_text("周明负责核价", timeout=9000)
        expect(self.p.locator(".decision-main")).to_contain_text("12:42")
        self.button("查看最新进度")
        for _ in range(2):
            expect(self.p.locator("h1")).to_contain_text("周明负责核价")
            expect(self.p.locator(".decision-main")).to_contain_text("12:42")
            expect(self.p.get_by_role("link", name="办理核价协助")).to_be_visible()
            expect(self.p.get_by_role("button", name="预览保存")).to_have_count(0)
            self.assertEqual(self.db(desk), private)
            self.p.reload()
        self.reply("说明原因并退回", "请再确认甲费用")
        self.p.reload()
        expect(self.p.get_by_label("内部售价（USD）")).to_have_value("872.56")
        expect(self.p.locator(".decision-main")).to_contain_text("请再确认甲费用")


@override_settings(GX_MR_RATES=True)
class PrivateRecovery(TestCase):
    def test_no_fallback_for_changed_authority_same_offer_new_draft_or_unattributed_input(self):
        people = seed()
        lin, buyer = people["lin"], people["zhou"]
        uid = returned(people)
        body = dict(inquiry=uid)
        rates = {r["code"]: r for r in read(buyer, "compare", object=uid)}
        first, second = rates["A-71"], rates["B-29"]
        edit_b = dict(link=second["link"], sale="938.06", reason="仅本人可见的成本余量")
        with principal(lin.user) as a:
            desk = workspace.board(a, body)["desk"]
            saved = cowork.sync(
                a, body | dict(basis=desk["basis"], revision=0, view=dict(tab="summary", working=edit_b))
            )
            self.assertEqual(cowork.resume(a, body)["view"], saved["view"])

        act(
            buyer,
            "mail.unlink",
            dict(id=first["link"], version=first["link_version"], reason="只重新核对甲"),
        )
        with principal(lin.user) as a:
            self.assertEqual(workspace.board(a, body)["desk"]["prior_edit"]["reason"], edit_b["reason"])
            self.assertNotIn("prior_edit", cowork.resume(a, body))
            self.assertIsNone(cowork.resume(a, body)["view"])
            self.assertNotIn(
                "prior_edit", workspace.board(replace(a, authority=a.authority + 1), body)["desk"]
            )
        with principal(buyer.user) as a:
            self.assertNotIn(edit_b["reason"], str(workspace.board(a, body)))

        desk = Workspace.objects.get(actor=lin)
        Workspace.objects.filter(pk=desk.pk).update(view=saved["view"])
        with principal(lin.user) as a:
            self.assertNotIn("prior_edit", workspace.board(a, body)["desk"])
        desk.save(update_fields=["view"])
        act(
            lin,
            "draft.save",
            edit(
                row(lin, uid),
                "更新乙正式稿",
                link=second["link"],
                sale="955.11",
                valid_before=clock("12:00", 26).isoformat(),
            ),
        )
        with principal(lin.user) as a:
            self.assertNotIn("prior_edit", workspace.board(a, body)["desk"])
