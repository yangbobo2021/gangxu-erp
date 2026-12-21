# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Accept one lossless tool encoding, never an ambiguous or ungrounded restriction."""

import json

from django.test import TestCase

from acceptance import test_read_plan


class EncodedRows(TestCase):
    setUp = test_read_plan.Roles.setUp
    ask = test_read_plan.Roles.ask

    def test_same_grounded_selection_in_both_forms(self):
        text = "只留可核价的行"
        rule = {"only": "eligible", "answer": "visible", "instruction": text}
        for who in ("zhou", "lin"):
            results = []
            for index, form in enumerate((rule, json.dumps(rule))):
                job, _ = self.ask(who + str(index), who, ["compare", "arrange"], text, row_filter=form)
                self.assertEqual(job["state"], "ready")
                results.append(job["result"])
            self.assertEqual(results[0], results[1])
            self.assertEqual(results[0]["view"]["layout"]["scope"], "eligible")
            self.assertIn("A-71", str(results[0]["cards"]))
            self.assertNotIn("C-03", str(results[0]["references"]))

    def test_malformed_duplicate_and_unverified_values_cannot_reach_the_table(self):
        text = "仅列可核价方案"
        rule = {"only": "eligible", "instruction": text}
        encoded = json.dumps(rule)
        for index, bad in enumerate(
            [
                encoded[:-1],
                encoded[:-1] + ', "only":"blocked"}',
                encoded + " " + encoded,
                json.dumps(encoded),
                json.dumps([rule]),
                json.dumps(dict(rule, more=True)),
                json.dumps(dict(rule, instruction="只看不能用的")),
                json.dumps(dict(rule, answer="unspecified")),
                '{"instruction":' + "[" * 1100,
                '{"instruction":' + "x" * 5000,
            ]
        ):
            with self.subTest(case=index):
                job, _ = self.ask(str(index), "lin", ["compare"], text, row_filter=bad)
                self.assertEqual(job["state"], "failed")
                self.assertNotIn("result", job)
                self.assertNotIn("RecursionError", job["detail"])
                self.assertNotIn("只看不能用的", job["detail"])
