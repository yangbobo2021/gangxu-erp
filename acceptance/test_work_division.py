# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""The same program with different qualifications. No user identity may be substituted."""

from django.test import TestCase
from core.access import principal
from core.contracts import Problem
from core.models import Job, Receipt
from dev.journey import opening, row
from dev.returned import read, edit
from dev.scenario import seed, act, clock, attach
from modules.procurement.models import RateHelp, OfficeTerms, Selection
from runtime.operations import execute
from .test_work_methods import grant


class Division(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.people = seed()
        cls.lin, cls.buyer, cls.tang = (cls.people[k] for k in ("lin", "zhou", "tang"))
        cls.uid, cls.next_uid = opening(cls.people)
        cls.quote = row(cls.lin, cls.uid)
        cls.neighbor = row(cls.lin, cls.next_uid)
        clock("11:20", advance=True)

    def tearDown(self):
        self.assertEqual(row(self.lin, self.next_uid), self.neighbor)
        self.assertEqual(self.quote, row(self.lin, self.uid))

    def offers(self, person):
        for i in (7, 8, 9):
            attach(person, self.uid, i)
        return [x for x in read(person, "compare", object=self.uid) if x["eligible"]]

    def check(self, person, rate):
        data = edit(self.quote, "本人确认费用和时效", link=rate["link"])
        act(person, "buy.check", data)
        return data

    def price(self, person, data):
        d = act(person, "draft.save", data | dict(sale="880", valid_before=clock("17:00", 15)))
        return data | dict(draft=d["object"], draft_version=d["version"])

    def respond(self, member, kind, pk, decision, **kwargs):
        return act(
            member,
            kind,
            dict(
                id=pk,
                version=Job.objects.get(pk=pk).version,
                decision=decision,
                reason="同票交接",
                **kwargs,
            ),
        )

    def test_sales_own_draft_only_under_both_grants(self):
        with self.assertRaises(Problem):
            attach(self.lin, self.uid, 7)
        t = OfficeTerms.objects.create(team=self.lin.team, self_buy=True)
        with self.assertRaises(Problem):
            attach(self.lin, self.uid, 7)
        permission = grant(self.lin, "self_buy")
        offers = self.offers(self.lin)
        data = self.check(self.lin, offers[0])
        with self.assertRaises(Problem):
            act(self.lin, "buy.select", data)
        selection = self.price(self.lin, data)
        with principal(self.lin.user) as a:
            pre = execute(a, "buy.select", "preview", dict(data=selection))
        self.lin.user.user_permissions.remove(permission)
        with self.assertRaises(Problem):
            act(self.lin, "buy.select", selection)
        self.lin.user.user_permissions.add(permission)
        with principal(self.lin.user) as a:
            with self.assertRaises(Problem):
                execute(
                    a, "buy.select", "commit", dict(data=selection, ticket=pre["ticket"], key="reopened")
                )
        t.self_buy = False
        t.save()
        with self.assertRaises(Problem):
            act(self.lin, "buy.select", selection)
        t.self_buy = True
        t.save()
        act(self.lin, "buy.select", selection)
        self.assertFalse(RateHelp.objects.exists())
        self.assertEqual(Selection.objects.get().facts["draft"], selection["draft"])

    def test_costs_alone_cannot_complete_a_quote(self):
        OfficeTerms.objects.create(team=self.lin.team, full_price=True)
        rates = self.offers(self.buyer)
        request = edit(self.quote, "请交整份售价稿", to=self.buyer.id, due_at=clock("12:05"))
        with self.assertRaises(Problem):
            act(self.lin, "buy.request", request)
        grant(self.buyer, "price_for")
        job = act(self.lin, "buy.request", request)["object"]
        self.respond(self.buyer, "buy.respond", job, "accept")
        data = self.check(self.buyer, rates[0])
        with self.assertRaises(Problem):
            self.price(self.buyer, data)
        for r in rates[1:]:
            self.check(self.buyer, r)
        with self.assertRaises(Problem):
            self.respond(self.buyer, "buy.respond", job, "return")
        d = self.price(self.buyer, data)
        self.respond(self.buyer, "buy.respond", job, "return", draft=d["draft"], draft_version=1)
        self.assertEqual(RateHelp.objects.get(pk=job).scope["delivered"]["draft"], d["draft"])
        with self.assertRaises(Problem):
            self.price(self.buyer, data)
        manager = self.people["chen"]
        grant(manager, "decide_draft")
        review = act(self.lin, "draft.submit", d | dict(to=manager.pk, due_at=clock("12:20")))
        self.respond(manager, "draft.respond", review["object"], "accept")
        act(manager, "buy.select", d | dict(review=review["object"], review_version=2))
        self.assertEqual(Receipt.objects.filter(action="buy.select").count(), 1)

    def test_renew_only_after_sale_expires_without_reviving_the_first_delivery(self):
        OfficeTerms.objects.create(team=self.lin.team, full_price=True)
        grant(self.buyer, "price_for")
        rates = self.offers(self.buyer)
        request = edit(self.quote, "委托整份核价和定价", to=self.buyer.id, due_at=clock("12:05"))
        first = act(self.lin, "buy.request", request)["object"]
        self.respond(self.buyer, "buy.respond", first, "accept")
        data = [self.check(self.buyer, r) for r in rates][0]
        old = act(self.buyer, "draft.save", data | dict(sale="885", valid_before=clock("11:45")))
        self.respond(self.buyer, "buy.respond", first, "return", draft=old["object"], draft_version=1)
        clock("11:44", advance=True)
        with self.assertRaises(Problem):
            act(self.lin, "buy.request", request)
        clock("11:45", advance=True)
        self.assertTrue(
            all(r["checked"] for r in read(self.lin, "compare", object=self.uid) if r["eligible"])
        )
        fresh = act(self.lin, "buy.request", request)["object"]
        self.respond(self.buyer, "buy.respond", fresh, "accept")
        with self.assertRaises(Problem):
            self.respond(
                self.buyer, "buy.respond", fresh, "return", draft=old["object"], draft_version=1
            )
        current = self.price(self.buyer, data)
        self.respond(self.buyer, "buy.respond", fresh, "return", draft=current["draft"], draft_version=1)
        self.assertNotEqual(current["draft"], old["object"])
        self.assertEqual(RateHelp.objects.get(pk=first).scope["delivered"]["draft"], old["object"])
        submit = current | dict(to=self.buyer.pk, due_at=clock("12:15"))
        with self.assertRaises(Problem):
            act(self.lin, "draft.submit", submit)
        grant(self.buyer, "decide_draft")
        confirm = act(self.lin, "draft.submit", submit)
        self.respond(self.buyer, "draft.respond", confirm["object"], "accept")
        act(self.buyer, "buy.select", current | dict(review=confirm["object"], review_version=2))
        self.assertEqual(Selection.objects.get().facts["draft"], current["draft"])

    def test_single_temporary_post_cannot_read_prices_or_pass_on_the_authority(self):
        self.offers(self.buyer)
        grant(self.tang, "ask_for")
        req = edit(
            self.quote,
            "临时请采购核价",
            to=self.tang.id,
            buyer=self.buyer.id,
            until=clock("11:40"),
            due_at=clock("12:05"),
        )
        pk = act(self.lin, "cover.offer", req)["object"]

        def reply(member, decision, uid=None):
            return self.respond(member, "cover.handle", pk, decision, inquiry=uid or self.uid)

        reply(self.tang, "accept")
        with self.assertRaises(Problem):
            reply(self.tang, "ask", self.next_uid)
        with self.assertRaises(Problem):
            read(self.tang, "compare", object=self.uid)
        with self.assertRaises(Problem):
            act(
                self.tang,
                "buy.request",
                edit(self.quote, "扩大范围", to=self.buyer.pk, due_at=clock("12:05")),
            )
        reply(self.tang, "ask")
        with self.assertRaises(Problem):
            reply(self.tang, "ask")
        reply(self.lin, "recall")
        self.assertEqual(Job.objects.get(pk=pk).owner, self.lin)
        h = RateHelp.objects.get()
        self.assertEqual(h.requester, self.tang)
        self.assertEqual(h.job.due_at, clock("12:05"))
        self.assertEqual(h.job.owner, self.lin)
        self.assertEqual(h.job.pending, self.buyer)
        self.assertFalse(h.scope["free_choice"])

    def test_expiry_during_cover_keeps_the_customer_and_rejects_the_old_preview(self):
        grant(self.tang, "ask_for")
        order = act(
            self.lin,
            "cover.offer",
            edit(
                self.quote,
                "只代提请",
                to=self.tang.id,
                buyer=self.buyer.id,
                until=clock("11:40"),
                due_at=clock("12:05"),
            ),
        )
        pk = order["object"]
        self.respond(self.tang, "cover.handle", pk, "accept", inquiry=self.uid)
        data = dict(id=pk, inquiry=self.uid, version=2, reason="委托核价", decision="ask")
        with principal(self.tang.user) as a:
            ticket = execute(a, "cover.handle", "preview", dict(data=data))["ticket"]
        clock("11:41", advance=True)
        with principal(self.tang.user) as a:
            with self.assertRaises(Problem):
                execute(a, "cover.handle", "commit", dict(data=data, ticket=ticket, key="expired"))
        from runtime import tracking

        tracking.tick(self.lin.team_id)
        tracking.tick(self.lin.team_id)
        self.assertEqual(Job.objects.get(pk=pk).state, "returned")
        self.assertEqual(Job.objects.get(pk=pk).owner, self.lin)
        self.assertFalse(RateHelp.objects.exists())
