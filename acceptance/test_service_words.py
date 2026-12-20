# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""The place of weighing is not a purchase of warehouse services."""

from django.test import TestCase
from core.access import principal
from core.contracts import Problem
from dev.journey import drafted, make_drafts, row, review
from dev.scenario import clock, seed
from runtime.operations import execute
from acceptance.transfer import incoming, read


class ServiceScope(TestCase):
    def setUp(self):
        self.people = seed()
        self.seller = self.people["lin"]
        self.buyer = self.people["zhou"]
        self.uid, _ = drafted(self.people)
        self.initial = row(self.seller, self.uid)
        clock("13:00", advance=True)

    def bookend(self, text):
        b = next(d for d in read(self.buyer, self.uid, "drafts") if d["code"] == "B-29")
        data = {
            "id": self.uid,
            "version": self.initial["version"],
            "link": b["link"],
            "draft": b["id"],
            "draft_version": b["version"],
            "reason": "确认选乙",
        }
        with principal(self.buyer.user) as a:
            preview = execute(a, "buy.select", "preview", {"data": data})
        incoming(self.seller, self.uid, "LC-184 " + text)
        with principal(self.buyer.user) as a, self.assertRaises(Problem):
            execute(
                a,
                "buy.select",
                "commit",
                {"data": data, "ticket": preview["ticket"], "key": "old"},
            )
        self.assertFalse(
            any(o["eligible"] for o in read(self.buyer, self.uid, "compare"))
        )
        self.assertIn("service", row(self.seller, self.uid)["missing"])

    def test_exclusion_with_added_service_and_unchanged_measurements(self):
        self.bookend("毛重 120 kg，不含进口清关，但要送到客户指定库房。")

    def test_added_service_before_exclusion(self):
        self.bookend("请追加目的地派送，无需安排起运地提货，还是 15 箱。")

    def test_warehouse_count_is_not_a_request_for_delivery(self):
        origin = self.initial["checks"]["service"]
        incoming(self.seller, self.uid, "LC-184 仓库同事正在复称，毛重待确认。")
        pending = row(self.seller, self.uid)
        self.assertEqual(pending["missing"], ["gross_kg"])
        self.assertEqual(pending["checks"]["service"], origin)
        doc = incoming(
            self.seller, self.uid, "LC-184 仓库确认实重 236 kg。", at="12:14"
        )
        review(self.seller, self.uid, doc, ["gross_kg"], {"gross_kg": "236"})
        self.assertEqual(row(self.seller, self.uid)["checks"]["service"], origin)
        make_drafts(self.people, self.uid, codes=["B-29"])
