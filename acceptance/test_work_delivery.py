# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Real commands and audit. A valid procurement right cannot widen a fixed hand-off."""

from django.test import TestCase
from core.access import principal
from core.contracts import Problem
from core.models import Job, Receipt
from dev.journey import offered, row
from dev.returned import edit, read
from dev.scenario import act, clock, seed
from modules.procurement.models import RateCheck, RateHelp
from runtime.operations import execute


class Delegation(TestCase):
    def setUp(self):
        self.people = seed()
        self.lin, self.buyer = self.people["lin"], self.people["zhou"]
        self.uid, self.other = offered(self.people)
        self.quote = row(self.lin, self.uid)
        self.original = row(self.lin, self.other)
        self.links = {r["code"]: r["link"] for r in read(self.buyer, "compare", object=self.uid)}
        self.ask = edit(self.quote, "复核已有回价", due_at=clock("11:56"), to=self.buyer.pk)

    def request(self, **kwargs):
        self.job = act(self.lin, "buy.request", self.ask | kwargs)["object"]

    def respond(self, decision):
        return act(
            self.buyer,
            "buy.respond",
            dict(
                id=self.job,
                decision=decision,
                reason="按本票原件办理",
                version=Job.objects.get(pk=self.job).version,
            ),
        )

    def check(self, code):
        return act(self.buyer, "buy.check", edit(self.quote, "对照档位", link=self.links[code]))

    def test_only_one_even_for_a_qualified_person(self):
        self.request(targets=[self.links["B-29"]])
        self.respond("accept")
        checks = {r["source"]: r for r in read(self.buyer, "evidence", object=self.uid)}
        self.assertEqual([x["code"] for x in checks["rate.linked"]["value"]["items"]], ["B-29"])
        self.assertEqual(checks["rate.total"]["state"], "unknown")
        before = Receipt.objects.count()
        with self.assertRaises(Problem):
            self.check("A-71")
        self.assertEqual(Receipt.objects.count(), before)
        self.assertFalse(RateCheck.objects.exists())
        self.check("B-29")
        self.respond("return")
        order = RateHelp.objects.get(pk=self.job)
        self.assertEqual([c["code"] for c in order.checks], ["B-29"])
        self.assertEqual(row(self.lin, self.other), self.original)
        self.assertEqual(row(self.lin, self.uid)["owner_id"], self.lin.id)

    def test_legacy_scope_and_repeated_reference_are_not_a_license(self):
        with self.assertRaises(Problem):
            self.request(targets=[self.links["A-71"]] * 2)
        self.request()
        item = RateHelp.objects.get(pk=self.job)
        item.scope.pop("boundary")
        item.save()
        with self.assertRaises(Problem):
            self.respond("accept")
        self.respond("decline")
        self.assertEqual(Job.objects.get(pk=self.job).owner, self.lin)

    def test_close_intake_does_not_strand_a_pending_help_or_lose_earlier_work(self):
        self.request()
        self.respond("accept")
        self.check("B-29")
        with self.settings(GX_WORK_PAUSED=True):
            data = dict(id=self.job, version=2, reason="返岗接回")
            with self.assertRaises(Problem):
                act(self.people["chen"], "buy.recall", data)
            act(self.lin, "buy.recall", data)
            with self.assertRaises(Problem):
                self.request()
        self.assertEqual(Job.objects.get(pk=self.job).state, "returned")
        self.assertEqual(RateCheck.objects.count(), 1)
        self.request()

    def test_contact_transfer_discloses_invitation_and_rechecks_work_in_progress(self):
        self.request()
        manager = self.people["chen"]
        assign = edit(self.quote, "转客户", to=manager.pk)
        with principal(self.lin.user) as a:
            note = execute(a, "inquiry.assign", "preview", dict(data=assign))["impact"]["follow_up"]
        for phrase in ("林悦", "周明", "陈岚", "11:56", "未接手"):
            self.assertIn(phrase, note)
        act(self.lin, "inquiry.assign", assign)
        take = edit(row(manager, self.uid), "接手本票")
        with principal(manager.user) as a:
            prior = execute(a, "inquiry.accept", "preview", dict(data=take))
        self.respond("accept")
        with principal(manager.user) as a:
            with self.assertRaises(Problem):
                execute(
                    a, "inquiry.accept", "commit", dict(data=take, ticket=prior["ticket"], key="old")
                )
            latest = execute(a, "inquiry.accept", "preview", dict(data=take))["impact"]["follow_up"]
            self.assertIn("周明已接手", latest)
            self.assertIn("交回给陈岚", latest)
            self.assertIn("11:56", latest)
            decline = execute(a, "inquiry.decline", "preview", dict(data=take))["impact"]["follow_up"]
            self.assertIn("交回给林悦", decline)
        self.assertEqual(row(self.lin, self.uid)["owner_id"], self.lin.pk)
        act(manager, "inquiry.accept", take)
        self.assertEqual(Job.objects.get(pk=self.job).owner, self.buyer)
        self.assertEqual(row(self.lin, self.other), self.original)

    def test_scope_expires_and_a_different_person_can_receive_return_after_shift(self):
        self.request()
        self.respond("accept")
        self.check("A-71")
        with self.assertRaises(Problem):
            self.respond("return")
        data = dict(id=self.job, version=2, decision="release", reason="改班请接回")
        with principal(self.buyer.user) as a:
            ticket = execute(a, "buy.respond", "preview", dict(data=data))["ticket"]
        manager = self.people["chen"]
        act(self.lin, "inquiry.assign", edit(self.quote, "转客户", to=manager.pk))
        act(manager, "inquiry.accept", edit(row(manager, self.uid), "接回客户"))
        with principal(self.buyer.user) as a:
            with self.assertRaises(Problem):
                execute(a, "buy.respond", "commit", dict(data=data, ticket=ticket, key="old"))
        clock("11:57", advance=True)
        with self.assertRaises(Problem):
            self.check("B-29")
        self.respond("release")
        self.assertEqual(Job.objects.get(pk=self.job).owner, manager)
        self.assertEqual(row(self.lin, self.other), self.original)
