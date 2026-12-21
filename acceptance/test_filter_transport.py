# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""The unrestricted value sent as one JSON scalar must not lose any authorized offer."""

import json

from django.test import TestCase

from acceptance import test_read_plan


class DefaultComparison(TestCase):
    setUp = test_read_plan.Roles.setUp
    ask = test_read_plan.Roles.ask

    def test_unrestricted_alternatives_preserve_evidence_and_ownership(self):
        question = "哪些方案符合，分别由谁核过"
        expected = None
        for index, form in enumerate(("all", json.dumps("all"))):
            job, _ = self.ask(
                str(index), "lin", ["compare", "owner"], question, row_filter=form
            )
            self.assertEqual(job["state"], "ready")
            result = job["result"]
            self.assertEqual(result["view"]["layout"]["scope"], "all")
            self.assertIn("林悦", str(result["cards"]))
            for code in ("A-71", "B-29", "C-03"):
                self.assertIn(code, str(result["references"]))
            if expected is not None:
                self.assertEqual(result, expected)
            expected = result

    def test_quoted_scalar_must_not_create_a_restriction(self):
        for index, form in enumerate(
            [json.dumps("eligible"), json.dumps("blocked"), json.dumps(json.dumps("all"))]
        ):
            with self.subTest(case=index):
                job, _ = self.ask(
                    str(index), "zhou", ["compare"], "核对全部报价", row_filter=form
                )
                self.assertEqual(job["state"], "failed")
                self.assertNotIn("result", job)
