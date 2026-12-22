# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""A zero subtotal never negates live duties. Distinguish a denied tool from a scoped answer."""

from django.test import TestCase

from .test_channel import setup, message, Folder
from .test_mr_runs import answer, command, api
from .doubles import Reply
from runtime import assistance, intake


class WorkCounts(TestCase):
    def test_empty_subset_and_real_work_in_one_answer(self):
        p = setup()
        intake.collect("SHA-A", Folder(message("询价 GH-421"), message("询价 DL-640")))
        job = api(p["su"], "start", **command(question="核对在办事项和超时情况"))
        self.assertTrue(assistance.work_once(Reply(answer("work owner next late"))))
        result = api(p["su"], "progress", id=job["id"])["result"]
        self.assertEqual(result["total"], 2)
        actual = {c["kind"]: c["lines"] for c in result["cards"]}
        self.assertEqual(len(actual["work"]), 2)
        self.assertIn("苏禾", str(actual["owner"]))
        self.assertIn("超时", str(actual["late"]))
        self.assertNotIn("没有匹配的在办事项", str(result))
