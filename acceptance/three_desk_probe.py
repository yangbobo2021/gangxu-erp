# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""One public UI journey. Only the isolated mail carrier and test clock run outside the UI."""

from base64 import b64decode

from django.test import override_settings
from playwright.sync_api import expect

from core.access import principal
from core.models import Event
from dev.returned import letter, office, returned
from dev.scenario import act, clock
from dev.journey import review, row
from modules.inquiry.models import Demand, Inquiry
from modules.mailroom.models import Arrival
from modules.pricing.models import Draft
from modules.procurement.models import Selection, RateHelp
from runtime import cowork, intake
from .test_adopt import edit, pair, rows
from .test_mr_evidence import receive
from .test_channel import Folder
from .test_mr_pricing import associate
from .test_resume_web import TwoDesks


class Inbox(Folder):
    def fetch(self, uid):
        return self.items[int(uid) - 1]

    def deliver(self, minute, subject, body, packing=False):
        at = clock(minute, 24, advance=True)
        self.items.append((at, b64decode(letter(subject, body, at, packing))))
        intake.collect("SHA-A", self)


@override_settings(GX_MR_RATES=True)
class ThreeDesks(TwoDesks):
    def prepare(self):
        office(self.people)
        self.box = Inbox()
        self.box.deliver(
            "12:10",
            "询价 LC-184",
            "PVG 到 FRA。纸质笔记本，15 箱，毛重 120 kg。机场到机场，直达优先。",
            True,
        )
        self.box.deliver("12:11", "询价 LC-185", "另请核对 LC-185，6 箱印刷品，60 kg。")
        intake.collect("SHA-A", self.box)
        self.assertFalse(Inquiry.objects.filter(team_id="SHA-A").exists())
        self.assertEqual(Arrival.objects.count(), 2)
        return Demand.objects.values().get(reference="LC-185")

    def intake_action(self, p, button, reason):
        self.button(button, p)
        p.locator("dialog textarea").fill(reason)
        self.confirm(p)
        expect(p.locator("#in-receipt")).to_contain_text("回执")

    def test_clarification_during_local_edits_reopens_without_stale_consent(self):
        self.db(self.prepare)
        self.login("su")
        p = self.p
        self.intake_action(p, "约定复查", "保留冲突，等本票澄清")
        p.get_by_label("品名", exact=True).fill("纸质笔记本")
        p.get_by_label("客户要求", exact=True).fill("直达优先")
        p.get_by_label("毛重", exact=True).fill("120")
        p.locator("[name=reuse]").check()
        reason = p.get_by_label("核对依据", exact=True)
        reason.fill("只看了第一封")
        before = reason.bounding_box()["y"]
        self.db(
            lambda: self.box.deliver(
                "12:12", "Re: LC-184", "确认 LC-184 毛重 125 kg，体积 1.3 m³，2026-12-29 09:00 货好。"
            )
        )
        expect(p.locator("#in-new")).to_be_visible(timeout=13000)
        self.assertAlmostEqual(reason.bounding_box()["y"], before, delta=2)
        self.shot("21-arrived-while-editing")
        self.button("重新核对")
        expect(p.locator(".in-mails")).to_contain_text("确认 LC-184 毛重 125 kg")
        expect(p.get_by_label("品名", exact=True)).to_have_value("纸质笔记本")
        expect(p.get_by_label("客户要求", exact=True)).to_have_value("直达优先")
        expect(p.get_by_label("毛重", exact=True)).to_have_value("125")
        expect(p.locator(".in-refresh")).to_contain_text("120 kg")
        expect(p.locator(".in-refresh")).to_contain_text("只看了第一封")
        expect(reason).to_have_value("")
        expect(p.locator("#in-edit input:checked")).to_have_count(0)
        expect(p.get_by_label("毛重依据", exact=True).locator("option:checked")).to_contain_text("02")
        self.shot("22-compare-again")
        self.button("选用有值项")
        reason.fill("按客户最新来信核实")
        self.button("预览登记")
        expect(p.locator("dialog")).to_contain_text("125 kg")
        self.assertFalse(self.db(lambda: Inquiry.objects.filter(team_id="SHA-A").exists()))
        self.button("确认办理")
        expect(p.locator(".in-times")).to_contain_text("待接 林悦")
        row = self.db(lambda: Inquiry.objects.get(team_id="SHA-A"))
        self.assertEqual((row.gross_kg, row.checks), (125, {}))

    def test_change_of_owner_does_not_carry_private_edits(self):
        self.db(self.prepare)
        self.login("su")
        p = self.p
        p.get_by_label("品名", exact=True).fill("未提交的旧输入")
        peer = self.new_page()
        self.login("su", peer)
        self.intake_action(peer, "派发", "请林悦核对本票")
        sales = self.new_page()
        self.login("lin", sales)
        self.intake_action(sales, "接手", "由我跟进")
        expect(sales.get_by_label("品名", exact=True)).not_to_have_value("未提交的旧输入")
        self.button("刷新")
        expect(p.locator(".in-times")).to_contain_text("主责 林悦")
        expect(p.locator("#in-edit")).to_have_count(0)
        expect(p.locator("#work")).not_to_contain_text("未提交的旧输入")
        self.shot("23-owner-updated")
        self.assertFalse(self.db(lambda: Inquiry.objects.filter(team_id="SHA-A").exists()))

    def test_changed_terms_require_return_in_both_sales_views(self):
        def arrange():
            intake.configure("SHA-A", enabled=True, model=False)
            clock("12:10", 24, advance=True)
            uid = receive(self.people, pair())
            seller, buyer = self.people["lin"], self.people["zhou"]
            origin = next(r for r in rows(seller, "mail", object=uid) if r["category"] == "client")
            act(seller, "party.confirm", dict(inquiry=uid, link=origin["id"], reason="核对付款方"))
            order = act(
                seller,
                "buy.request",
                edit(row(seller, uid), to=buyer.pk, due_at=clock("12:48", 24).isoformat()),
            )
            act(
                buyer,
                "buy.respond",
                dict(id=order["object"], version=order["version"], decision="accept", reason="接手"),
            )
            review(seller, uid, origin["id"], ["preference"])
            return uid

        uid = self.db(arrange)
        self.login("lin")
        p = self.p
        p.goto(self.live_server_url + "/inquiries/" + uid)
        card = p.locator(".case-step")
        expect(card).to_be_visible()
        self.shot("25-await-return")
        with self.subTest("overview"):
            self.assertIn("等周明退回", card.inner_text())
            self.assertNotIn("正在核价", card.inner_text())
        self.button("查看核价进度")
        expect(p.locator(".help-row")).to_contain_text("核价依据已变")
        expect(p.get_by_role("button", name="请同事核价")).to_have_count(0)
        self.shot("26-active-terms")

    def first(self):
        p = self.duty
        expect(p.locator(".in-diff")).to_contain_text("120 kg")
        expect(p.locator(".in-diff")).to_contain_text("125 kg")
        self.shot("01-conflict", p)
        self.intake_action(p, "约定复查", "重量不一致，等有权联系人核实")
        expect(p.locator(".in-next")).to_contain_text("已安排")
        self.db(
            lambda: self.box.deliver(
                "12:12", "Re: LC-184", "确认 LC-184 毛重 125 kg，体积 1.3 m³，2026-12-29 09:00 货好。"
            )
        )
        expect(p.locator(".in-diff")).to_contain_text("已有补件", timeout=13000)
        p.get_by_label("品名", exact=True).fill("纸质笔记本")
        p.get_by_label("客户要求", exact=True).fill("直达优先")
        self.button("选用有值项", p)
        p.locator("[name=reuse]").check()
        p.get_by_label("核对依据", exact=True).fill("按客户确认和首封原件，普通项目可沿用")
        self.button("预览登记", p)
        expect(p.locator("dialog")).to_contain_text("同时核实 7 项")
        self.shot("02-invite", p)
        self.button("确认办理", p)
        expect(p.locator(".in-times")).to_contain_text("待接 林悦")
        uid = self.db(lambda: str(Inquiry.objects.get(team_id="SHA-A").pk))
        self.assertEqual(self.db(lambda: Inquiry.objects.get(pk=uid).owner.name), "苏禾")
        return uid

    def take_sales(self):
        p = self.p
        invite = p.locator(".in-ticket").filter(has_text="LC-184")
        expect(invite).to_contain_text("待我接手", timeout=13000)
        invite.click()
        self.intake_action(p, "接手", "本人跟进，核实客户和服务")
        expect(self.duty.locator(".in-times")).to_contain_text("主责 林悦", timeout=13000)
        p.get_by_role("link", name="打开询价", exact=True).click()
        self.button("核实客户与付款方")
        self.button("确认办理")
        self.button("核实客户原话")
        f = p.locator("dialog [data-review]")
        expect(f.locator(".verify-row")).to_have_count(1)
        expect(f).to_contain_text("直达优先")
        f.locator("[name=d_preference]").select_option("accept")
        expect(f).to_contain_text("中转仅作备选")
        expect(f).not_to_contain_text("允许中转")
        self.shot("24-preference")
        f.locator("[name=transfer_policy]").select_option("prefer_direct")
        f.locator("[name=reason]").fill("直达是偏好，不能承诺")
        self.confirm()
        expect(p.locator(".case-step")).to_contain_text("请同事核价")
        self.shot("03-sales")

    def ask(self):
        self.button("请同事核价")
        self.p.get_by_label("请谁核价").select_option(str(self.people["zhou"].pk))
        self.confirm()

    def purchase(self, first):
        buyer = self.review
        if first:
            link = buyer.get_by_role("link", name="LC-184 · 待我接手核价")
        else:
            link = buyer.get_by_role("link", name="办理核价协助")
        expect(link).to_be_visible(timeout=10000)
        link.click()
        self.reply("接手核价")
        if first:
            for phrase in ("C-03", "服务范围不同", "缺安检费"):
                expect(buyer.locator(".batch")).to_contain_text(phrase)
            self.shot("04-scope", buyer)
            for code in ["A-71", "B-29"]:
                self.button("关联 " + code, buyer)
                expect(buyer.locator("dialog")).to_contain_text("尚未核价")
                self.confirm(buyer)
        if self.check_supplement:
            prompt = buyer.locator(".supplement")
            expect(prompt).to_contain_text("货量与本票不符" if first else "件数、毛重和体积相符")
            self.button("核对 B-29 补证", buyer)
            expect(buyer.locator("dialog")).to_contain_text("245 kg")
            self.shot("18-before" if first else "19-after", buyer)
            if first:
                self.button("关闭", buyer)
            else:
                self.confirm(buyer)
                expect(prompt).to_have_count(0)
                expect(buyer.locator(".rate-coverage")).to_contain_text("已核 0/2")
        for i, (code, amount) in enumerate(
            zip(["A-71", "B-29"], ["562.50", "627.60"] if first else ["632.50", "706.00"], strict=True)
        ):
            self.button("核对 " + code, buyer)
            expect(buyer.locator('[data-panel="costs"]')).to_contain_text(amount)
            self.reply("确认核价")
            expect(buyer.locator(".rate-coverage")).to_contain_text(f"已核 {i + 1}/2")
            if i == 0:
                expect(buyer.get_by_role("button", name="交回核价结果")).to_have_count(0)
        self.shot("05-initial" if first else "08-recheck", buyer)
        self.reply("交回核价结果", "核对两份，丙服务范围不同且安检费不明")
        buyer.get_by_role("link", name="查看本票工作", exact=True).click()
        expect(buyer.locator("h1")).to_contain_text("核价已交回")
        nxt = self.p.get_by_role("link", name="继续本票办理", exact=True)
        expect(nxt).to_be_visible(timeout=10000)
        nxt.click()
        expect(self.p.locator(".decision-main")).to_contain_text("2 份有效核价")
        expect(self.p.locator(".decision-status")).to_contain_text("丙服务范围不同且安检费不明")

    def initial_drafts(self):
        for code, label, price in (("A-71", "甲", "815"), ("B-29", "乙", "860")):
            self.button("填写 " + code + " 售价")
            self.p.get_by_label("内部售价（USD）").fill(price)
            self.button("预览保存")
            self.button("确认保存" + label + "稿")
            expect(self.p.get_by_text("已保存，尚未送选", exact=True)).to_be_visible()
        self.assertEqual(self.db(lambda: Draft.objects.filter(sequence=1).count()), 2)
        self.shot("06-first-drafts")

    def change(self):
        p = self.p
        self.button("继续调整")
        self.db(
            lambda: self.box.deliver(
                "12:21", "更正 LC-184", "仅 LC-184 毛重更正为 245 kg。LC-185 不变。"
            )
        )
        expect(p.locator(".decision-main")).to_contain_text("245 kg", timeout=9000)
        self.assertEqual(self.db(lambda: Inquiry.objects.get(pk=self.uid).gross_kg), 125)
        expect(p.locator("[data-choice=send]")).to_have_count(0)
        impact = p.locator(".weight-impact")
        for text in ("第 1 版暂停", "增加 70.00", "增加 78.40", "计费 245 kg", "仍需重新核价"):
            expect(impact).to_contain_text(text)
        self.shot("07-correction")
        p.get_by_role("link", name="核对待办补件").click()
        expect(p.locator("#in-edit [name=gross_kg]")).to_have_value("245")
        p.locator("#in-edit [name=use_gross_kg]").check()
        p.locator("#in-edit [name=reuse]").check()
        p.locator("#in-edit textarea").fill("只采信本次毛重")
        self.button("预览关联")
        self.button("确认办理")
        expect(p.locator("#in-receipt")).to_contain_text("回执")
        p.get_by_role("link", name="打开询价", exact=True).click()
        expect(p.locator(".case-step")).to_contain_text("请同事核价")

    def results(self):
        self.assertEqual(self.neighbor, Demand.objects.values().get(reference="LC-185"))
        self.assertEqual(Arrival.objects.count(), 4)
        self.assertEqual(RateHelp.objects.filter(job__state="done").count(), 2)
        self.assertEqual(Event.objects.filter(kind="rate_check").count(), 4)
        q = Inquiry.objects.get(pk=self.uid)
        self.assertEqual(
            (q.owner.name, q.gross_kg, q.due_at, q.replied_at), ("林悦", 245, clock("14:10", 24), None)
        )
        d = Draft.objects.get(picked_at__isnull=False)
        self.assertEqual(
            (d.picked_by.name, d.sequence, d.snapshot["cost"], d.snapshot["profit"]),
            ("周明", 2, "706.00", "182.60"),
        )
        self.assertEqual(Draft.objects.filter(sequence=1, picked_at=None).count(), 2)
        self.assertNotIn("允许中转", d.snapshot["customer_text"])
        self.assertIn(
            "按直飞条件" if self.check_supplement else "是否中转待核", d.snapshot["customer_text"]
        )
        self.assertEqual(Selection.objects.get().facts["draft"], str(d.id))
        self.assertEqual(Event.objects.filter(kind="selection").count(), 1)

    def test_mail_to_one_internal_selection(self):
        self.walk(False)

    def test_compare_the_supplement_before_and_after_the_customer_change(self):
        self.walk(True)

    def walk(self, check_supplement):
        self.check_supplement = check_supplement
        self.neighbor = self.db(self.prepare)
        self.duty = self.new_page()
        self.review = self.new_page(390, 844)
        self.login("su", self.duty)
        self.login("lin")
        self.login("zhou", self.review)
        self.uid = self.first()
        self.take_sales()
        self.ask()
        self.purchase(True)
        self.initial_drafts()
        self.change()
        self.ask()
        self.purchase(False)
        self.save("B-29", "乙", "888.60")
        self.send("乙")
        self.accept()
        self.select("乙")
        expect(self.p.locator(".decision-status")).to_contain_text("尚未回复客户")
        self.shot("09-selection")
        self.db(self.results)
        if self.check_supplement:
            self.button("查看选用回执", self.review)
            self.button("当时的采购原件", self.review)
            proof = self.review.locator("dialog pre").filter(has_text="without intermediate stops")
            proof.scroll_into_view_if_needed()
            expect(proof).to_be_in_viewport()
            self.shot("20-current-source", self.review)

    def test_open_supplement_while_the_other_desk_checks_the_rate(self):
        self.uid = self.db(lambda: returned(self.people))
        self.start()
        seller, buyer = self.p, self.review

        def keep_prior_work():
            with principal(self.people["lin"].user) as actor:
                status = cowork.resume(actor, {"inquiry": self.uid})
                cowork.sync(
                    actor,
                    dict(
                        inquiry=self.uid,
                        basis=status["basis"],
                        revision=status["revision"],
                        view={"tab": "summary"},
                    ),
                )
            return associate(self.people["zhou"], self.uid, "B-proof")

        key = self.db(keep_prior_work)
        seller.goto(self.compare)
        self.ask_rates()
        buyer.goto(self.compare)
        self.reply("接手核价")
        seller.reload()
        seller.locator('.offer[data-code="B-29"]').click()
        proof = seller.get_by_role("button", name="定位补证", exact=True)
        expect(proof).to_be_visible()
        self.check("B-29")
        expect(seller.locator("[data-live-note]")).to_contain_text("进度已变化", timeout=9000)
        self.shot("27-prior-page")
        proof.click()
        expect(seller.locator(".original")).to_be_visible()
        self.shot("28-target")
        expect(seller.locator(".original")).to_have_attribute("data-origin", key["object"])
        expect(seller.locator(".original")).to_contain_text("without intermediate stops")
        self.button("采购比选")
        seller.locator('.offer[data-code="B-29"]').click()
        expect(proof).to_be_visible()
        self.db(
            lambda: act(
                self.people["zhou"],
                "mail.unlink",
                dict(id=key["object"], version=key["version"], reason="撤销本票补证"),
            )
        )
        proof.click()
        expect(seller.locator("main")).to_contain_text("指定原件已变化或不可见")
        self.shot("29-target-removed")
        expect(seller.locator(".original")).to_have_count(0)
        expect(seller.locator("main")).not_to_contain_text("without intermediate stops")
        self.button("查看可用原件")
        expect(seller.locator(".original")).to_be_visible()
        expect(seller.locator(".doc-nav")).not_to_contain_text("MR-B-proof.eml")
        self.assertEqual(self.db(lambda: Selection.objects.count()), 0)

    def test_review_new_proof_and_reopen_the_accepted_sources(self):
        self.uid = self.db(lambda: returned(self.people))
        self.start()
        seller, buyer = self.p, self.review
        key = self.db(lambda: associate(self.people["zhou"], self.uid, "B-proof"))
        buyer.reload()
        expect(buyer.locator(".decision-status")).to_contain_text("1 份当前有效")
        self.shot("10-previous-scope", buyer)
        with self.subTest("before recheck"):
            self.assertNotIn("本票核价已完成", buyer.locator(".decision-main").inner_text())
        seller.goto(self.compare)
        self.ask_rates()
        buyer.goto(self.compare)
        self.reply("接手核价")
        seller.reload()
        seller.locator('.offer[data-code="A-71"]').click()
        expect(seller.locator(".handoff")).to_contain_text("已核 1/2")
        self.shot("11-not-delivered")
        with self.subTest("do not invite premature pricing"):
            self.assertEqual(seller.get_by_role("button", name="起草报价").count(), 0)
        self.check("B-29")
        self.reply("交回核价结果")
        buyer.get_by_role("link", name="查看本票工作", exact=True).click()
        seller.goto(self.live_server_url)
        self.save("B-29", "乙", "867.25")

        def originals(p, name, *, receipt=False, removed=False):
            if receipt:
                self.button("查看选用回执", p)
            self.button("当时的采购原件" if receipt else "核价依据", p)
            sheet = p.get_by_role("dialog")
            expect(sheet).to_contain_text("USD 2.80")
            self.shot(name, p)
            with self.subTest(name):
                body = sheet.inner_text()
                if removed:
                    self.assertNotIn("without intermediate stops", body)
                    self.assertIn("补证当前不可核对", body)
                else:
                    self.assertIn("without intermediate stops", body)
                    self.assertIn("本批直飞补证相符", body)
                    self.assertEqual(sheet.get_by_role("link", name="下载邮件原件").count(), 2)
            self.button("关闭", p)

        originals(seller, "12-sales-basis")
        self.send("乙")
        originals(buyer, "13-assigned-basis")
        self.accept()
        self.select("乙")
        originals(buyer, "14-purchase-receipt", receipt=True)
        originals(seller, "15-sales-receipt", receipt=True)
        self.db(
            lambda: act(
                self.people["zhou"],
                "mail.unlink",
                dict(id=key["object"], version=key["version"], reason="撤回补证关联"),
            )
        )
        seller.reload()
        originals(seller, "16-unavailable-proof", receipt=True, removed=True)
        self.assertEqual(self.db(lambda: Event.objects.filter(kind="selection").count()), 1)
