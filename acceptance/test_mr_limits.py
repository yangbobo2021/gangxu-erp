# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Protect each instruction in a mixed request and observe the actual page."""

from django.test import TestCase
from playwright.sync_api import expect

from core.models import Event, Receipt, Run
from runtime import assistance, intake
from .browser import Browser
from .doubles import Reply
from .test_adopt import Timeline, pair, rows
from .test_channel import setup
from .test_mr_runs import answer, api, command


def collect():
    intake.configure("SHA-A", enabled=True, model=False)
    intake.collect("SHA-A", Timeline(pair().items[0]))


class Boundaries(TestCase):
    def setUp(self):
        self.su = setup()["su"]
        collect()
        self.item = rows(self.su)[0]

    def ask(self, q, *tasks):
        before = Event.objects.count(), Receipt.objects.count()
        pk = api(self.su, "start", **command(self.item, q))["id"]
        self.assertTrue(assistance.work_once(Reply(answer(*tasks))))
        info = api(self.su, "progress", id=pk)
        self.assertEqual((Event.objects.count(), Receipt.objects.count()), before)
        self.assertEqual(info["state"], "ready")
        self.assertFalse(info.get("landing"))
        return info["result"]

    def test_open_alone_and_multiple_prohibitions(self):
        for lookup in ("open", "evidence open"):
            result = self.ask("高亮有出入的依据。只查阅。先不派人。", lookup, "limit", "limit")
            self.assertFalse(result["gaps"])
            self.assertEqual(result["view"]["id"], self.item["id"])
            self.assertEqual(len(result["view"]["anchors"]), 2)
            self.assertEqual(
                [c["part"] for c in result["cards"] if c["kind"] == "limit"], ["只查阅。", "先不派人。"]
            )

    def test_independent_gap_stays_visible_and_does_not_cancel_read(self):
        result = self.ask(
            "打开差异出处。核一下在办期限。暂不改动。另查这周的成交额。",
            "open",
            "date",
            "limit",
            "unsupported",
        )
        self.assertEqual(len(result["gaps"]), 1)
        self.assertIn("成交额", result["gaps"][0])
        self.assertEqual(len(result["view"]["anchors"]), 2)
        self.assertEqual(result["effect"], "read_only")

    def test_missing_or_conditional_or_shared_target_stops_location(self):
        for q, tasks in [
            ("定位原件。还有前提。", ("open",)),
            ("只在对方同意时定位。", ("open unsupported",)),
            ("如果银行已经入账。再打开。", ("stay unsupported", "open")),
            ("联合处理。打开原件。", ("joint", "open")),
        ]:
            result = self.ask(q, *tasks)
            self.assertTrue(result["gaps"], q)
            self.assertIsNone(result["view"], q)

    def test_explicit_no_navigation_wins_even_after_open(self):
        result = self.ask("打开差异。还是留在原处。只列证据。", "open", "stay", "evidence")
        self.assertIsNone(result["view"])
        self.assertFalse(result["gaps"])
        self.assertIn("保留当前页面", str(result["cards"]))


class Location(Browser):
    def test_open_without_evidence_label_with_unrelated_request(self):
        self.db(collect)
        self.login("su")
        p = self.p
        p.locator(".in-ticket").click()
        self.button("我的助理")
        p.locator("#work-ask textarea").fill("高亮冲突出处。先不移交。另查本月收入。")
        self.button("提问")
        top = p.locator(".turn").first
        expect(top).to_have_attribute("data-state", "queued")
        before = self.db(lambda: (Receipt.objects.count(), Event.objects.count()))
        self.assertTrue(
            self.db(lambda: assistance.work_once(Reply(answer("open", "limit", "unsupported"))))
        )
        expect(top).to_have_attribute("data-state", "ready")
        expect(top).to_contain_text("本月收入")
        expect(top).to_contain_text("未登记")
        expect(top).to_contain_text("已核对页面")
        labels = p.locator(".primary-source")
        expect(labels).to_have_count(2)
        expect(labels.first).to_contain_text("120 kg")
        expect(labels.last).to_contain_text("125 kg")
        self.assertEqual(self.db(lambda: Run.objects.get().landing["effect"]), "view_only")
        self.assertEqual(self.db(lambda: (Receipt.objects.count(), Event.objects.count())), before)
        self.shot("two-sources-and-a-gap")
