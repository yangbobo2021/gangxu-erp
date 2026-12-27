# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Evidence the buyer has seen is not automatically a promise the seller can make."""

from django.test import override_settings
from playwright.sync_api import expect

from core.contracts import Problem
from dev.returned import returned
from modules.procurement.models import RateHelp
from .test_adopt import perform
from .test_mr_pricing import associate
from .test_resume_rates import detach
from .test_resume_web import TwoDesks


@override_settings(GX_MR_RATES=True)
class ProofDecision(TwoDesks):
    def prepare(self, linked="ABC"):
        def office():
            uid = returned(self.people)
            detach(self.people, uid)
            for key in linked:
                associate(self.people["zhou"], uid, key)
            return uid

        self.uid = self.db(office)
        self.start()
        self.p.goto(self.compare)
        self.ask_rates()
        self.review.goto(self.compare)
        self.reply("接手核价")

    def test_phone_points_to_the_actual_letter_and_keeps_a_supplier_choice(self):
        self.prepare()
        p = self.review
        self.button("客户原件", p)
        nav = p.locator(".doc-nav")
        expect(nav).to_contain_text("供应商资料")
        body = p.locator("article.original")
        expect(body).to_contain_text("245 kg")
        current = body.locator(":scope > h3").inner_text()

        def check():
            active = nav.locator(".chosen")
            expect(body).to_have_attribute("data-origin", active.get_attribute("data-id"))
            expect(active).to_be_in_viewport(ratio=0.98)
            expect(active).to_have_attribute("aria-current", "true")

        check()
        expect(nav.locator(".chosen")).to_contain_text("客户来件")
        expect(nav.locator(".chosen")).to_contain_text("更正 LC-184")
        self.shot("client-letter-selected", p)
        vendor = nav.get_by_role("button").filter(has_text="MR-B.eml")
        vendor.click()
        expect(body).to_contain_text("B-29")
        self.shot("vendor-must-stay-visible", p)
        check()
        expect(nav.locator(".chosen")).to_be_focused()
        self.assertEqual(current, "更正 LC-184")
        p.set_viewport_size({"width": 320, "height": 700})
        check()
        vendor.press("Enter")
        check()
        self.shot("vendor-visible-320", p)

    def both_checked(self):
        p = self.review
        for code in ("A-71", "B-29"):
            self.check(code)
        expect(p.locator(".rate-coverage")).to_contain_text("已核 2/2")
        notice = p.locator("#notice")
        expect(notice).to_contain_text("待交回")
        box = notice.bounding_box()
        act = p.get_by_role("button", name="交回核价结果", exact=True)
        target = act.bounding_box()
        self.assertTrue(
            box["y"] + box["height"] <= target["y"] or target["y"] + target["height"] <= box["y"]
        )
        self.shot("without-proof-return" if p.locator(".supplement").count() else "with-proof-return", p)

    def test_handback_without_adopting_does_not_certify_a_direct_route(self):
        self.prepare()
        p = self.review
        expect(p.locator(".rate-coverage")).to_contain_text("B-29 有直飞补证待核")
        self.button("核对 B-29", p)
        expect(p.locator('[data-panel="costs"]')).to_contain_text("直飞补证待核")
        self.both_checked()
        p.reload()
        expect(p.locator(".rate-coverage")).to_contain_text("B-29 有直飞补证待核")
        self.button("交回核价结果", p)
        expect(p.locator("dialog")).to_contain_text("不采用")
        reason = p.get_by_label("办理原因", exact=True).input_value()
        summary = p.locator("dialog .return-facts")
        for term in ("245 kg", "A-71", "B-29"):
            expect(summary).to_contain_text(term)
        expect(summary).not_to_contain_text("全程直飞有据")
        self.assertIn("不能承诺直飞", reason)
        self.assertNotIn("全程直飞有据", reason)
        self.button("预览变化", p)
        for term in ("B-29", "不能承诺直飞", "林悦"):
            expect(p.locator("dialog")).to_contain_text(term)
        self.shot("without-proof-preview", p)
        self.button("确认办理", p)
        expect(p.locator(".help-row").first).to_contain_text("已交回")
        self.p.goto(self.live_server_url + "/decisions/" + self.uid)
        main = self.p.locator(".decision-main")
        expect(main).to_contain_text("本轮依据未证实直飞")
        expect(main).not_to_contain_text("全程直飞有据")
        expect(main).not_to_contain_text("MR-B-proof")
        self.shot("without-proof-sales")

    def test_unlinked_exclusion_is_available_for_review_without_giving_mail_access(self):
        self.prepare("AB")
        p = self.review
        self.both_checked()
        self.button("交回核价结果", p)
        reason = p.get_by_label("办理原因", exact=True).input_value()
        self.assertLessEqual(len(reason), 100)
        for term in ("C-03", "服务范围不同", "缺安检费"):
            self.assertIn(term, reason)
        self.assertNotIn("MR-C.eml", reason)
        self.assertIn("缺安检费明细", reason)
        self.assertIn("是否已含待核", reason)
        amounts = (
            "632.50",
            "706.00",
            "计费重 245 kg",
            "含安检费 USD 20.00",
            "12-28 18:00",
        )
        facts = p.locator("dialog .return-facts")
        for amount in amounts:
            expect(facts).to_contain_text(amount)
            self.assertNotIn(amount, reason)
        expect(facts.locator("input,textarea,[contenteditable]")).to_have_count(0)
        before = facts.inner_text()
        expect(p.locator("dialog .reason-full")).to_have_text(reason)
        self.shot("return-separated", p)
        reason = reason + " 请销售留意直达优先。"
        p.get_by_label("办理原因", exact=True).fill(reason)
        expect(p.locator("dialog .reason-full")).to_have_text(reason)
        self.assertEqual(facts.inner_text(), before)
        p.locator("dialog .reason-input").scroll_into_view_if_needed()
        expect(p.locator("dialog .reason-full")).to_be_in_viewport()
        self.shot("return-full-note", p)
        self.button("预览变化", p)
        confirm = p.locator("dialog")
        self.assertEqual(facts.inner_text(), before)
        expect(confirm).to_contain_text("核价人")
        expect(confirm).to_contain_text(reason)
        self.shot("excluded-paid-scope", p)
        self.button("确认办理", p)
        expect(p.locator(".help-row").first).to_contain_text("已交回")
        sales = self.p
        sales.goto(self.live_server_url + "/decisions/" + self.uid)
        status = sales.locator(".decision-status")
        status.get_by_text("核价人交回说明", exact=True).click()
        expect(status).to_contain_text("缺安检费")
        expect(status.get_by_text(reason, exact=True)).to_be_visible()
        expect(status.locator(".return-facts")).to_have_text(before)
        for amount in amounts:
            expect(status.locator(".return-facts")).to_contain_text(amount)
        expect(sales.locator(".decision-main")).not_to_contain_text("C-03")
        self.shot("excluded-in-handback", sales)
        sales.goto(self.compare)
        expect(sales.locator(".batch-rate")).to_have_count(0)
        expect(sales.locator("body")).not_to_contain_text("MR-C.eml")

    def test_newly_available_optional_proof_invalidates_an_old_return_preview(self):
        self.prepare()
        self.both_checked()

        def check_originals():
            buyer = self.people["zhou"]
            job = RateHelp.objects.get(inquiry=self.uid, job__state="accepted").job
            data = dict(id=str(job.pk), version=job.version, reason="核对费用", decision="return")
            with self.settings(GX_HIDDEN={"MR-B-proof.eml"}):
                old = perform(buyer, "buy.respond", "preview", {"data": data})
            self.assertEqual(old["impact"]["deferred_proofs"], [])
            with self.assertRaisesMessage(Problem, "预览依据变化"):
                perform(
                    buyer,
                    "buy.respond",
                    "commit",
                    dict(data=data, ticket=old["ticket"], key="older-proof"),
                )
            job.refresh_from_db()
            self.assertEqual(job.state, "accepted")
            fresh = perform(buyer, "buy.respond", "preview", {"data": data})
            self.assertEqual([x[0] for x in fresh["impact"]["deferred_proofs"]], ["B-29"])

        self.db(check_originals)

    def test_associated_proof_changes_the_evidence_and_keeps_two_prices(self):
        self.prepare()
        p = self.review
        self.button("核对 B-29 补证", p)
        expect(p.locator("dialog")).to_contain_text("245 kg")
        self.confirm(p)
        expect(p.locator(".supplement")).to_have_count(0)
        self.both_checked()
        expect(p.locator(".rate-coverage")).not_to_contain_text("有直飞补证待核")
        handback = p.get_by_role("button", name="交回核价结果", exact=True)
        old = handback.bounding_box()
        # The old banner collapsed after 4.4s. Measure through that real boundary without input.
        p.wait_for_timeout(5000)
        self.assertAlmostEqual(handback.bounding_box()["y"], old["y"], delta=1)
        self.shot("no-jump-after-return", p)
        self.button("交回核价结果", p)
        reason = p.get_by_label("办理原因", exact=True).input_value()
        terms = ("245 kg", "632.50", "706.00", "全程直飞有据", "预计 2 天", "舱位未确认")
        for term in terms:
            expect(p.locator("dialog .return-facts")).to_contain_text(term)
            self.assertNotIn(term, reason)
        self.button("预览变化", p)
        expect(p.locator("dialog")).to_contain_text(reason)
        for term in terms:
            expect(p.locator("dialog .return-facts")).to_contain_text(term)
        self.shot("handback-scope", p)
        self.button("确认办理", p)
        expect(p.locator(".help-row").first).to_contain_text("已交回")
        self.p.goto(self.live_server_url + "/decisions/" + self.uid)
        main = self.p.locator(".decision-main")
        expect(main).to_contain_text("全程直飞有据")
        expect(main).not_to_contain_text("本轮依据未证实直飞")
        expect(main).to_contain_text("706.00")
        self.shot("with-proof-sales")
        self.button("查看核价回执")
        for term in terms:
            expect(self.p.locator("dialog .return-facts")).to_contain_text(term)
        self.p.keyboard.press("Escape")
        self.save("B-29", "乙", "832.12")
        self.p.goto(self.live_server_url + "/inquiries/" + self.uid + "#drafts")
        drafts = self.p.locator(".drafts")
        drafts.locator('[data-code="B-29"]').first.click()
        expect(drafts.locator(".customer-copy")).to_contain_text("832.12")
        expect(drafts).not_to_contain_text("中转方案仅供内部比选")
        expect(drafts.locator(".route-duty")).to_contain_text("有直飞依据")
        follow = drafts.get_by_role("link", name="核对售价与内部选用")
        expect(follow).to_be_visible()
        self.shot("direct-route-history")
        drafts.locator('[data-code="A-71"]').last.click()
        expect(drafts.locator(".route-duty")).to_contain_text("需要中转")
        expect(drafts.locator(".route-duty")).not_to_contain_text("有直飞依据")
        expect(drafts.locator(".archived-copy")).to_contain_text("已失效")
        for v in ("当时毛重 125 kg", "计费重 217 kg", "不能沿用"):
            expect(drafts.locator(".archived-copy")).to_contain_text(v)
        expect(drafts.locator(".customer-copy")).to_contain_text("868.00")
        expect(drafts.get_by_text("核对内部售价", exact=True)).to_have_count(0)
        expect(follow).to_have_count(0)
        self.shot("transit-route-history")
        drafts.locator('[data-code="B-29"]').first.click()
        expect(drafts.locator(".archived-copy")).to_have_count(0)
        expect(drafts.locator(".customer-copy")).to_contain_text("832.12")
