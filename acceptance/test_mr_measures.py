# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Adjacent synthetic cases. A correction can quote the obsolete amount in either order."""

from django.test import TestCase

from core.access import principal
from core.contracts import Problem
from dev.scenario import act
from runtime import intake, operations
from .test_adopt import FIRST, Timeline, rows, manual
from .test_custody import pdf
from .test_channel import message, setup


class Figures(TestCase):
    def setUp(self):
        people = setup()
        self.user, self.next = people["su"], people["lin"]
        intake.configure("SHA-A", enabled=True, model=False)
        self.raw = message(
            "询价 LC-184", FIRST, parts=[pdf("Net Weight: 108 kg    Gross Weight: 125 kg")]
        )

    def collect(self, amend):
        later = message("Re: LC-184", "LC-184 " + amend + "。体积 1.3 m³，2026-12-29 09:00 货好。")
        intake.collect("SHA-A", Timeline(self.raw, later))
        return rows(self.user)[0]

    def test_registered_evidence_keeps_net_distinct(self):
        d = self.collect("复核后毛重为 125 kg")
        uid = act(self.user, "intake.confirm", manual(d, self.next))["object"]
        first = next(x for x in rows(self.user, "mail", object=uid) if x["parts"])
        with principal(self.user.user) as a:
            facts = operations.observations(a, dict(inquiry=uid, link=first["id"]))["observed"]
        self.assertEqual({x["value"] for x in facts if x["field"] == "gross_kg"}, {"120", "125"})

    def test_later_explicit_withdrawal_resolves_conflict(self):
        d = self.collect("更正，确认实重 125 kg，原来所填 120 kg 已作废")
        self.assertFalse(d["draft"]["differences"]["gross_kg"]["unresolved"])
        self.assertEqual(d["draft"]["suggestions"]["gross_kg"]["value"], "125")
        data = manual(d, self.next)
        bad = [x | {"value": "120"} if x["field"] == "gross_kg" else x for x in data["choices"]]
        with self.assertRaises(Problem):
            act(self.user, "intake.confirm", data | dict(choices=bad))
        act(self.user, "intake.confirm", data)

    def test_question_is_not_a_withdrawal(self):
        d = self.collect("毛重 125 kg，原记录 120 kg 作废吗？")
        self.assertTrue(d["draft"]["differences"]["gross_kg"]["unresolved"])
        with self.assertRaises(Problem):
            act(self.user, "intake.confirm", manual(d, self.next))

    def test_negated_withdrawal_is_not_a_revision(self):
        d = self.collect("现在 125 kg，之前 120 kg 并未作废")
        self.assertTrue(d["draft"]["differences"]["gross_kg"]["unresolved"])

    def test_reaffirming_unaffected_fields_still_allows_scoped_review(self):
        from .test_mr_evidence import SAME_USE

        d = self.collect("复核毛重 125 kg，之前 120 kg 作废。体积及件数不调整")
        uid = act(self.user, "intake.confirm", manual(d, self.next) | dict(for_pricing=SAME_USE))[
            "object"
        ]
        q = rows(self.user, "inquiry", object=uid)[0]
        self.assertEqual(q["missing"], ["preference"])
        self.assertEqual(q["gross_kg"], "125.000")

    def test_open_quantity_still_prevents_reuse(self):
        from .test_mr_evidence import SAME_USE

        d = self.collect("复核毛重 125 kg。件数待确认，体积不调整")
        with self.assertRaises(Problem):
            act(self.user, "intake.confirm", manual(d, self.next) | dict(for_pricing=SAME_USE))
