# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Exercise the tool as offered, then check the service result and zero business effects."""

from django.test import TestCase

from . import test_read_plan, test_proposal_evidence
from .test_proposal_evidence import candidate
from .transfer import hard_limit


class OfferRows(TestCase):
    setUp = test_read_plan.Roles.setUp
    ask = test_read_plan.Roles.ask

    def test_filter_differs_from_highlight_and_freight_scope(self):
        for rows, expected in (("eligible", False), ("all", True)):
            with self.subTest(rows=rows):
                question = "只看可核价的方案" if rows == "eligible" else "给我所有方案"
                job, core = self.ask(
                    rows,
                    "lin",
                    ["compare"],
                    question,
                    row_filter=rows,
                    columns=["code", "scope"],
                    codes=["B-29"],
                )
                fields = core.schema["properties"]
                self.assertIn("row_filter", fields)
                self.assertNotIn("scope", fields)
                self.assertEqual(job["state"], "ready")
                result = job["result"]
                view = result["view"]
                self.assertEqual(view["layout"]["scope"], rows)
                self.assertIn("scope", view["layout"]["columns"])
                self.assertEqual(view["marked"], [view["link"]])
                cards = str(result["cards"])
                self.assertIn("A-71", cards)
                self.assertIn("B-29", cards)
                self.assertEqual("C-03" in cards, expected)

    def test_no_matching_rows_never_expands_to_all_suppliers(self):
        hard_limit(self.people, self.uid)
        job, _ = self.ask("none", "zhou", ["compare"], "只保留可核价的回价", row_filter="eligible")
        self.assertEqual(job["state"], "ready")
        result = job["result"]
        self.assertIn("0 份可核价", str(result["cards"]))
        for code in ("A-71", "B-29", "C-03"):
            self.assertNotIn(code, str(result["cards"]))
        self.assertEqual(result["references"], [])
        self.assertIsNone(result["view"]["link"])

    def test_integer_does_not_lose_the_unambiguous_edit(self):
        job, _ = self.ask(
            "amount",
            "lin",
            ["prefill"],
            "替我给 A-71 预填 901 美元",
            prefill_code="A-71",
            sale=901,
        )
        self.assertEqual(job["state"], "ready")
        self.assertEqual(job["result"]["view"]["working"]["sale"], "901.00")
        self.assertIn("A-71 编辑中", str(job["result"]["cards"]))

    def test_bad_price_or_two_row_selectors_never_succeed(self):
        for i, args in enumerate(
            (
                {"sale": True},
                {"sale": "1 USD"},
                {"sale": 29},
                {"sale": 2},
                {"sale": 1, "row_filter": "all", "scope": "eligible"},
            )
        ):
            with self.subTest(args=args):
                job, _ = self.ask(
                    str(i),
                    "lin",
                    ["prefill"],
                    "给 B-29 填 1 美元",
                    prefill_code="B-29",
                    **args,
                )
                self.assertEqual(job["state"], "failed")


class RouteEvidence(TestCase):
    setUp = test_proposal_evidence.Evidence.setUp
    run_job = test_proposal_evidence.Evidence.run_job
    extract = test_proposal_evidence.Evidence.extract

    def test_exact_code_only_in_the_quoted_source(self):
        text = "LC-184 从北京首都机场（PEK）到伦敦希思罗机场（LHR）。备注 XLHR2"
        result = self.extract(
            text,
            candidate("origin", "PEK", "北京首都机场（PEK）"),
            candidate("destination", "LHR", "伦敦希思罗机场"),
            candidate("destination", "LHR", "XLHR2"),
        )
        self.assertEqual([item["value"] for item in result["items"]], ["PEK"])
        self.assertEqual(result["items"][0]["offset"], text.index("北京"))
        self.assertEqual(len(result["invalid"]), 2)
        self.assertIn("destination", result["missing"])
