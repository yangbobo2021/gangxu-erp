# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Inspect the skill sent to the worker, then check the delivered answers and effects."""

import json
from django.test import TestCase

from core.models import Event, Receipt
from dev.journey import row
from runtime import assistance, intake
from .test_adopt import pair, rows, setup
from .test_channel import Folder, message
from .test_mr_evidence import receive
from .test_mr_runs import api, command, answer
from .test_read_plan import Observe


class WorkScope(TestCase):
    def setUp(self):
        self.people = setup()
        self.su = self.people["su"]
        self.folder = Folder(pair().items[0])

    def ask(self, actor, req, *tasks):
        before = Event.objects.count(), Receipt.objects.count()
        pk = api(actor, "start", **req)["id"]
        model = Observe(answer(*tasks))
        assistance.work_once(model)
        result = api(actor, "progress", id=pk)
        self.assertEqual(before, (Event.objects.count(), Receipt.objects.count()))
        self.assertEqual(model.calls, 1)
        return model, result

    def check_tools(self, model, details):
        for option in (
            "work",
            "owner",
            "late",
            "next",
            "coverage",
            "unsupported",
            "missing",
            "changes",
            "evidence",
            "open",
        ):
            visible = option in {"work", "owner", "late", "next", "coverage", "unsupported"} | set(
                details
            )
            self.assertEqual(f'"{option}"' in json.dumps(model.schema), visible, option)
            self.assertEqual(option in model.instructions, visible, option)

    def test_board_no_spurious_detail_and_no_lost_question(self):
        intake.collect("SHA-A", self.folder)
        model, info = self.ask(
            self.su, command(question="现在有哪些事情归我？请逐一说明主责。"), "work", "owner"
        )
        self.check_tools(model, [])
        self.assertEqual(info["state"], "ready")
        result = info["result"]
        self.assertFalse(result["gaps"])
        self.assertIn("苏禾", str(result["cards"]))
        self.assertIsNone(result["view"])
        _, info = self.ask(
            self.su, command(question="列出我的事项。打开每封信的附件。"), "work", "unsupported"
        )
        self.assertTrue(info["result"]["gaps"])
        self.assertIsNone(info["result"]["view"])
        self.assertIn("苏禾", str(info["result"]["cards"]))

    def test_reject_disabled_option_instead_of_silently_ignoring_it(self):
        intake.collect("SHA-A", self.folder)
        _, info = self.ask(
            self.su, command(question="我负责的都有哪些？谁是主责？"), "work late missing", "owner next"
        )
        self.assertEqual(info["state"], "failed")
        self.assertFalse(info.get("result"))

    def test_letter_can_locate_both_sources(self):
        intake.collect("SHA-A", self.folder)
        model, info = self.ask(
            self.su, command(rows(self.su)[0], "请定位原文的差异。"), "evidence changes open"
        )
        self.check_tools(model, ["missing", "changes", "evidence", "open"])
        self.assertEqual(len(info["result"]["view"]["anchors"]), 2)

    def test_several_letters_can_compare_but_not_jump_to_one_without_a_target(self):
        self.folder.items.append(message("询价 LC-999", "空运 78 kg"))
        intake.collect("SHA-A", self.folder)
        targets = [dict(id=i["id"], version=i["version"]) for i in rows(self.su)]
        self.assertEqual(len(targets), 2)
        model, info = self.ask(
            self.su,
            command(question="逐一核对原件。打开那一封。", scope="demand", targets=targets),
            "evidence",
            "unsupported",
        )
        self.check_tools(model, ["missing", "changes", "evidence"])
        self.assertTrue(info["result"]["gaps"])
        self.assertIsNone(info["result"]["view"])

    def test_registered_scope_offers_fields_but_not_letter_navigation(self):
        uid = receive(self.people, pair())
        lin = self.people["lin"]
        model, info = self.ask(
            lin, command(row(lin, uid), "尚缺哪些字段？", scope="inquiries"), "missing"
        )
        self.check_tools(model, ["missing"])
        self.assertEqual(info["result"]["cards"][0]["kind"], "missing")
        self.assertIsNone(info["result"]["view"])
