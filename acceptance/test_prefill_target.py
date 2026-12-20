# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""V01 regression. The visible comparison set cannot pick a draft on behalf of the user."""

from django.test import TestCase
from playwright.sync_api import expect

from core.access import principal
from core.models import Receipt
from dev.journey import drafted
from dev.scenario import seed
from runtime import assistance, cowork
from .browser import Browser
from .doubles import Reply


def proposal(action, **options):
    first = "给我摆一个小表，只留能用的两家，按到货天数排，旁边对照费用和条款。"
    return first + action, {
        "tab": "compare",
        "panels": ["offers", "costs", "terms"],
        "columns": ["code", "supplier", "days", "cost", "transfer", "issues"],
        "sort": "days",
        "scope": "eligible",
        "goals": [{"part": first, "tasks": ["compare"]}, {"part": action, "tasks": ["prefill"]}],
        "codes": ["B-29", "A-71"],
        "sale": "868",
        **options,
    }


class CompareThenEdit(Browser):
    def test_old_proposal_with_list_and_unambiguous_request(self):
        self.db(lambda: drafted(self.people))
        before = self.db(Receipt.objects.count)
        self.login("lin")
        p = self.p
        p.locator(".record").filter(has_text="LC-184").click()
        self.button("询价助手")
        msg, data = proposal("焦点放 Birch 的 B-29，按 868 美元预填它的报价草稿")
        p.get_by_label("交代工作").fill(msg)
        self.button("提问")
        expect(p.locator(".turn")).to_have_attribute("data-state", "queued")
        self.assertTrue(self.db(lambda: assistance.work_once(Reply(data))))
        expect(p.locator(".turn")).to_contain_text("页面已核对")
        expect(p.locator(".offer[data-code]")).to_have_count(2)
        expect(p.locator(".offer[data-code]").first).to_have_attribute("data-code", "B-29")
        expect(p.locator(".offer[aria-pressed=true]")).to_have_attribute("data-code", "B-29")
        for part in ("terms", "costs"):
            expect(p.locator(f"[data-panel={part}]")).to_have_attribute("data-code", "B-29")
        self.shot("dual-target")
        expect(p.locator(".writing summary")).to_contain_text("B-29")
        expect(p.locator(".writing [name=sale]")).to_have_value("868.00")
        expect(p.locator(".turn")).to_contain_text("868.00")
        self.assertEqual(self.db(Receipt.objects.count), before)


class DistinctTargets(TestCase):
    def setUp(self):
        people = seed()
        self.user = people["lin"]
        self.uid, _ = drafted(people)
        self.count = Receipt.objects.count()

    def request(self, text, **options):
        msg, data = proposal(text, **options)
        with principal(self.user.user) as a:
            view = cowork.resume(a, {"inquiry": self.uid})
            job = assistance.start(
                a,
                {
                    "intent": "plan",
                    "tab": "summary",
                    "question": msg,
                    "key": "sample",
                    "inquiry": self.uid,
                    "basis": view["basis"],
                    "revision": view["revision"],
                },
            )
        self.assertTrue(assistance.work_once(Reply(data)))
        with principal(self.user.user) as a:
            result = assistance.progress(a, {"id": job["id"]})
        self.assertEqual(Receipt.objects.count(), self.count)
        return result

    def test_draft_for_slower_offer_declared_separately(self):
        job = self.request("只给 A-71 填 868 美元", prefill_code="A-71")
        self.assertEqual(job["state"], "ready")
        self.assertEqual(job["result"]["unanswered"], [])
        view = job["result"]["view"]
        self.assertEqual(len(view["marked"]), 2)
        self.assertEqual(view["link"], view["working"]["link"])
        self.assertIn("A-71 编辑中", str(job["result"]["cards"]))

    def test_legacy_reverse_does_not_prefill_first_or_cheapest(self):
        job = self.request("只为 B-29 预填 899", codes=["A-71", "B-29"], sale="899")
        self.assertEqual(job["state"], "ready")
        self.assertIn("B-29 编辑中", str(job["result"]["cards"]))

    def declined(self, text, **options):
        job = self.request(text, **options)
        if job["state"] == "ready":
            self.assertTrue(job["result"]["unanswered"])
            self.assertIsNone(job["result"]["view"]["working"])
        else:
            self.assertNotIn("result", job)

    def test_single_mark_does_not_erase_other_comparison_rows(self):
        job = self.request("仅为 B-29 预填 USD868", codes=["B-29"])
        self.assertEqual(job["state"], "ready")
        result = job["result"]
        self.assertEqual(result["view"]["working"]["sale"], "868.00")
        card = next(c for c in result["cards"] if c["kind"] == "compare")
        self.assertIn("A-71", str(card))
        self.assertIn("B-29", str(card))
        self.assertNotIn("C-03", str(card))

    def test_no_order_inference(self):
        self.declined("从这两家里挑一家填 868")

    def test_disagreement(self):
        self.declined("只为 A-71 填 868", codes=["B-29"], prefill_code="B-29")

    def test_code_digits_do_not_authorize_a_price(self):
        self.declined("先预填 B-29 的草稿", codes=["B-29"], sale="29")

    def test_ambiguous_target_requires_clarification(self):
        self.declined("给 A-71 或 B-29 填 868", prefill_code="B-29")
