# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Read the answer to each question. A correct number in a different card is insufficient."""

from django.test import TestCase

from dev.scenario import clock
from runtime import assistance, intake, tracking
from .test_adopt import rows
from .test_channel import Folder, message, setup
from .test_mr_runs import answer, api, command
from .test_read_plan import Observe


class Night(Folder):
    def fetch(self, uid):
        return clock("23:42:15" if uid == "1" else "23:52:26"), super().fetch(uid)[1]


class Clocks(TestCase):
    def setUp(self):
        self.su = setup()["su"]
        clock("23:58", advance=True)
        intake.collect(
            "SHA-A",
            Night(message("询价 CL-501", "空运 78 kg"), message("询价 CL-502", "空运 81 kg")),
        )

    def cards(self, req, *tasks):
        pk = api(self.su, "start", **req)["id"]
        assistance.work_once(Observe(answer(*tasks)))
        info = api(self.su, "progress", id=pk)
        self.assertEqual(info["state"], "ready")
        result = info["result"]
        self.assertFalse(result["gaps"])
        self.assertEqual(result["day"], "2026-12-14")
        return {c["part"]: "\n".join(c["lines"]) for c in result["cards"]}

    def test_each_part_has_its_own_answer(self):
        question = "今天我有哪些来件要处理？谁负责，什么时候到期？邮箱收全了吗？"
        cards = self.cards(command(question=question), "work", "owner", "date", "coverage")
        times = cards["什么时候到期？"]
        for ref, due, check in [("CL-501", "01:42:15", "00:12:15"), ("CL-502", "01:52:26", "00:22:26")]:
            line = next((s for s in times.splitlines() if ref in s), "")
            self.assertIn("期限 " + clock(due, day=15).isoformat(), line)
            self.assertIn("下次复查 " + clock(check, day=15).isoformat(), line)
        self.assertIn("2 / 2", cards["邮箱收全了吗？"])

    def test_mixed_clock_and_work_does_not_lose_times(self):
        cards = self.cards(command(question="谁在跟？何时到期？"), "owner", "today_only")
        self.assertIn("2026-12-15T01:52:26+08:00", cards["何时到期？"])

    def test_named_and_selected_scopes(self):
        q = "CL-502 何时复查？"
        one = next(i for i in rows(self.su) if i["reference"] == "CL-502")
        for req in (command(question=q), command(one, q)):
            times = self.cards(req, "date")[q]
            self.assertIn("2026-12-15T00:22:26+08:00", times)
            self.assertNotIn("CL-501", times)
            self.assertNotIn("01:42:15", times)

    def test_reminder_replaces_the_old_checkpoint_in_both_views(self):
        clock("00:13:12", day=15, advance=True)
        self.assertEqual(tracking.tick("SHA-A"), 1)
        q = "CL-501 还要等到什么时间复查？"
        one = next(i for i in rows(self.su) if i["reference"] == "CL-501")
        for req in (command(question=q), command(one, q)):
            pk = api(self.su, "start", **req)["id"]
            assistance.work_once(Observe(answer("date")))
            info = api(self.su, "progress", id=pk)
            self.assertEqual(info["state"], "ready")
            text = str(info["result"]["cards"])
            self.assertIn("当前业务日 2026-12-15", text)
            self.assertIn("下次复查 2026-12-15T00:43:12+08:00", text)
            self.assertIn("期限 2026-12-15T01:42:15+08:00", text)
            self.assertNotIn("00:12:15", text)
            self.assertNotIn("CL-502", text)

    def test_reminder_during_run_invalidates_the_old_answer(self):
        item = next(i for i in rows(self.su) if i["reference"] == "CL-501")
        clock("00:12", day=15, advance=True)
        pk = api(self.su, "start", **command(item, "何时复查？"))["id"]
        clock("00:13", day=15, advance=True)
        self.assertEqual(tracking.tick("SHA-A"), 1)
        model = Observe(answer("date"))
        assistance.work_once(model)
        self.assertEqual(api(self.su, "progress", id=pk)["state"], "stale")
        self.assertEqual(model.calls, 0)

    def test_calendar_question_has_no_list(self):
        q = "今天几月几日？"
        lines = self.cards(command(question=q), "today_only")[q]
        self.assertIn("2026-12-14", lines)
        self.assertNotIn("CL-", lines)

    def test_empty_scope_does_not_imply_today_is_deadline(self):
        q = "逾期事项什么时候到期？"
        lines = self.cards(command(question=q, filter="late"), "date")[q]
        self.assertIn("没有", lines)
        self.assertNotIn("CL-", lines)
