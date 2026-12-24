# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Assert commercial outcomes from public calls and stored records separately."""

from django.test import TestCase, override_settings
from core.access import principal
from core.contracts import Problem
from core.models import Job
from dev.returned import returned, read, edit
from dev.scenario import seed, act, clock
from dev.journey import row
from modules.pricing.models import Draft
from modules.procurement.models import RateHelp, Selection
from runtime import cowork, operations


@override_settings(GX_MR_RATES=True)
class SalesDecision(TestCase):
    def setUp(self):
        self.people = seed()
        self.lin, self.zhou = self.people["lin"], self.people["zhou"]
        self.uid = returned(self.people)
        self.q = row(self.lin, self.uid)
        self.b = next(x for x in read(self.lin, "compare", object=self.uid) if x["code"] == "B-29")

    def test_after_return_not_just_the_first_reply(self):
        self.assertEqual(RateHelp.objects.filter(job__state="done").count(), 2)
        self.assertEqual(Draft.objects.count(), 2)
        self.assertEqual(self.q["gross_kg"], "245.000")
        (decision,) = read(self.lin, "decisions")
        self.assertEqual(
            (decision["inquiry"], decision["owner"], decision["state"]), (self.uid, "林悦", "price")
        )
        rates = {r["code"]: r for r in decision["options"]}
        self.assertEqual(len(rates), 3)
        self.assertEqual((rates["A-71"]["cost"], rates["A-71"]["trial"]["profit"]), ("632.50", "235.50"))
        self.assertEqual((rates["B-29"]["cost"], rates["B-29"]["trial"]["profit"]), ("706.00", "162.00"))
        self.assertTrue(rates["B-29"]["receipt"])
        self.assertEqual(rates["B-29"]["previous"]["profit"], "240.40")
        self.assertIsNone(rates["C-03"]["trial"])
        self.assertEqual(read(self.zhou, "work"), [])
        with self.assertRaises(Problem):
            read(self.people["su"], "decisions")

    def test_private_price_and_two_deltas_then_record_one(self):
        with principal(self.lin.user) as a:
            _, basis = cowork.snapshot(a, self.uid)
            sync = dict(
                inquiry=self.uid,
                revision=0,
                basis=basis,
                view=dict(
                    tab="summary",
                    link=self.b["link"],
                    working=dict(
                        link=self.b["link"],
                        sale="891.70",
                        reason="核对时效",
                        valid_before="2026-12-27T17:00",
                    ),
                ),
            )
            result = cowork.sync(a, sync)
        self.assertEqual(result["trial"]["vs_sale"], "23.70")
        self.assertEqual(result["trial"]["vs_prior"], "-54.70")
        self.assertEqual(result["trial"]["profit"], "185.70")
        with principal(self.zhou.user) as a:
            self.assertIsNone(cowork.resume(a, {"inquiry": self.uid})["view"])
        payload = edit(
            self.q,
            "核对时效",
            link=self.b["link"],
            sale="891.70",
            valid_before=clock("17:00", 27).isoformat(),
            edit_revision=1,
        )
        with principal(self.lin.user) as a:
            ticket = operations.execute(a, "draft.save", "preview", dict(data=payload))["ticket"]
            sync["view"]["working"]["sale"] = "900.01"
            cowork.sync(a, sync | {"revision": 1})
        with self.assertRaises(Problem):
            with principal(self.lin.user) as a:
                operations.execute(
                    a, "draft.save", "commit", dict(data=payload, key="stale-save", ticket=ticket)
                )
        self.assertEqual(Draft.objects.count(), 2)
        outcome = act(self.lin, "draft.save", payload | dict(sale="900.01", edit_revision=2))
        self.assertEqual(Draft.objects.get(pk=outcome["object"]).snapshot["profit"], "194.01")
        self.assertEqual(Draft.objects.count(), 3)
        self.assertEqual(read(self.zhou, "work"), [])
        self.assertFalse(Job.objects.filter(purpose="draft_review").exists())
        self.assertFalse(Selection.objects.exists())
