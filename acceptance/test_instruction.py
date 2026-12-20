# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""An instruction to wait, a shipment reference and a quantity are different facts."""

from django.test import TestCase
from core.access import principal
from core.contracts import Problem
from core.models import Receipt
from dev.journey import drafted, make_drafts, review, row
from dev.scenario import act, clock, seed
from runtime.operations import execute
from .transfer import incoming, detach, read


class CustomerInstruction(TestCase):
    def setUp(self):
        self.people = seed()
        self.owner = self.people["lin"]
        self.buyer = self.people["zhou"]
        self.uid, self.other = drafted(self.people)
        self.before = row(self.owner, self.uid)
        self.neighbor = row(self.owner, self.other)
        self.draft = next(r for r in read(self.buyer, self.uid, "drafts") if r["code"] == "B-29")
        self.payload = {
            "id": self.uid,
            "version": self.before["version"],
            "link": self.draft["link"],
            "draft": self.draft["id"],
            "draft_version": self.draft["version"],
            "reason": "按核价确认原计划",
        }
        with principal(self.buyer.user) as a:
            self.ticket = execute(a, "buy.select", "preview", {"data": self.payload})["ticket"]
        clock("13:30", advance=True)

    def add(self, text, at="12:00"):
        return incoming(self.owner, self.uid, text, at=at)

    def assert_stopped(self):
        count = Receipt.objects.count()
        with principal(self.buyer.user) as a, self.assertRaises(Problem):
            execute(
                a, "buy.select", "commit", {"data": self.payload, "ticket": self.ticket, "key": "old"}
            )
        self.assertEqual(count, Receipt.objects.count())
        self.assertFalse(any(r["eligible"] for r in read(self.buyer, self.uid, "compare")))
        self.assertFalse(any(d["current"] for d in read(self.owner, self.uid, "drafts")))
        self.assertEqual(row(self.owner, self.other), self.neighbor)

    def test_another_reference_changes_only(self):
        for message in (
            "LC-184 这票原封不动，只改 LC-185 为 193 kg。",
            "请把 LC-185 改为 193 kg，LC-184 沿用原方案。",
        ):
            link = self.add(message)
            with self.subTest(message=message):
                with self.assertRaises(Problem):
                    review(self.owner, self.uid, link, ["gross_kg"], {"gross_kg": "193"})
                self.assertEqual(row(self.owner, self.uid), self.before)
                self.assertEqual(row(self.owner, self.other), self.neighbor)

    def test_ambiguous_multi_reference_is_never_applied_by_clicking_one(self):
        link = self.add("LC-184 和 LC-185，分别改为 178 kg 与 263 kg。")
        with self.assertRaises(Problem):
            review(self.owner, self.uid, link, ["gross_kg"], {"gross_kg": "263"})
        self.assert_stopped()

    def test_scope_replaces_service_even_if_weight_identical(self):
        link = self.add("LC-184 保持毛重 120 kg。服务改为送到客户仓库，含末端派送。")
        self.assert_stopped()
        self.assertIn("service", row(self.owner, self.uid)["missing"])
        with self.assertRaises(Problem):
            review(self.owner, self.uid, link, ["service"])
        origin = self.add("LC-184 现恢复为机场到机场。", "12:20")
        review(self.owner, self.uid, origin, ["service"])
        self.assertFalse(row(self.owner, self.uid)["missing"])
        make_drafts(self.people, self.uid, codes=["B-29"])

    def resume(self, link):
        return act(
            self.owner,
            "inquiry.verify",
            {
                "id": self.uid,
                "version": row(self.owner, self.uid)["version"],
                "link": link,
                "reason": "新客户原件明确允许继续",
                "accept": [],
                "reject": [],
                "resume_pricing": True,
            },
        )

    def test_pause_with_no_weight_change_requires_new_proof(self):
        hold = self.add("LC-184 仍是 15 箱，先不要确认价格，等我邮件。")
        self.assert_stopped()
        with self.assertRaises(Problem):
            self.resume(hold)
        notice = self.add("LC-184 毛重 120 kg。", "12:10")
        with self.assertRaises(Problem):
            self.resume(notice)
        self.assert_stopped()
        new = self.add("LC-184 可以恢复核价，继续报价。", "12:21")
        self.assert_stopped()
        self.resume(new)
        self.assertFalse(row(self.owner, self.uid)["holds"])
        make_drafts(self.people, self.uid, codes=["B-29"])
        detach(self.owner, new)
        self.assert_stopped()

    def test_pending_number_is_not_a_change_instruction(self):
        doc = self.add("LC-184 的 227 kg 还没核准，先不要改重量。")
        with self.assertRaises(Problem):
            review(self.owner, self.uid, doc, ["gross_kg"], {"gross_kg": "227"})
        self.assert_stopped()
        self.assertIn("gross_kg", row(self.owner, self.uid)["missing"])
