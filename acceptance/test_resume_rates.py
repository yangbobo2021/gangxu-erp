# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Hand back an agreed set, including when originals arrive after an invitation."""

from django.test import TestCase, override_settings

from core.access import principal
from core.contracts import Problem
from core.models import Event, Job, Receipt
from dev.journey import review, row
from dev.returned import edit, letter, read, returned
from dev.scenario import act, clock, seed
from modules.inquiry.models import Demand
from modules.procurement.models import RateHelp, Selection
from runtime import workspace
from .test_adopt import choose, perform
from .test_mr_pricing import associate, pricing


def detach(people, uid):
    for r in read(people["zhou"], "compare", object=uid):
        act(
            people["zhou"],
            "mail.unlink",
            dict(id=r["link"], version=r["link_version"], reason="重核原件归属"),
        )


@override_settings(GX_MR_RATES=True)
class ResumeRates(TestCase):
    def setUp(self):
        self.people = seed()
        self.seller, self.buyer = self.people["lin"], self.people["zhou"]
        self.uid = returned(self.people)
        self.q = row(self.seller, self.uid)
        self.neighbor = Demand.objects.values().get(reference="LC-185")
        detach(self.people, self.uid)

    def attach(self, codes):
        for code in codes:
            associate(self.buyer, self.uid, code)

    def request(self, buyer=None):
        self.buyer = buyer or self.buyer
        self.job = act(
            self.seller,
            "buy.request",
            edit(self.q, "请核本票有效回价", to=self.buyer.id, due_at=clock("12:45", 24).isoformat()),
        )["object"]
        self.assertEqual(Job.objects.get(pk=self.job).owner, self.seller)
        self.respond("accept")
        self.assertEqual(Job.objects.get(pk=self.job).owner, self.buyer)

    def response(self, decision):
        return dict(
            id=self.job,
            version=Job.objects.get(pk=self.job).version,
            decision=decision,
            reason="只核当前原件",
        )

    def respond(self, decision):
        return act(self.buyer, "buy.respond", self.response(decision))

    def check(self, code):
        offer = pricing(self.buyer, self.uid)[code]
        return act(self.buyer, "buy.check", edit(self.q, "核对费用与中转条件", link=offer["link"]))

    def blocked(self):
        count = Receipt.objects.count()
        with self.assertRaises(Problem):
            self.respond("return")
        self.assertEqual(Receipt.objects.count(), count)
        self.assertEqual(Job.objects.get(pk=self.job).state, "accepted")

    def finish(self):
        self.respond("return")
        help_ = RateHelp.objects.get(pk=self.job)
        self.assertEqual({c["code"] for c in help_.checks}, {"A-71", "B-29"})
        for check in help_.checks:
            proof = Event.objects.get(kind="rate_check", object=check["link"], version=check["version"])
            self.assertEqual((str(proof.receipt_id), proof.actor_id), (check["receipt"], self.buyer.pk))
        self.assertEqual(Job.objects.get(pk=self.job).state, "done")
        self.assertFalse(read(self.buyer, "work"))
        self.assertEqual(self.q, row(self.seller, self.uid))
        self.assertEqual(self.neighbor, Demand.objects.values().get(reference="LC-185"))
        return help_

    def test_missing_approved_offer_never_shrinks_open_scope(self):
        self.request()
        self.attach("CA")
        self.check("A-71")
        self.blocked()
        with principal(self.buyer.user) as a:
            progress = workspace.page(a, {"inquiry": self.uid})["coverage"]
        self.assertEqual((progress["done"], progress["total"]), (1, 2))
        self.assertEqual(progress["missing"], ["B-29"])
        self.assertNotIn("MR-B-proof", str(progress))
        with principal(self.seller.user) as a:
            seller = workspace.page(a, {"inquiry": self.uid})["coverage"]
        self.assertEqual((seller["done"], seller["total"]), (1, 2))
        self.assertFalse(seller["missing"])
        self.attach("B")
        self.blocked()
        self.check("B-29")
        self.finish()

    def test_incomplete_linked_set_before_request_and_approval_withdrawal(self):
        self.attach("A")
        self.request()
        self.check("A-71")
        self.blocked()
        with self.settings(GX_HIDDEN={"MR-B.eml"}):
            self.blocked()
        self.attach("B")
        self.check("B-29")
        self.finish()

    def test_no_transfer_waits_for_proof_and_does_not_count_it_as_an_offer(self):
        at = clock("12:10", 24)
        message = letter("Re: LC-184", "LC-184 全程禁止中转。", at)
        act(
            self.people["su"],
            "intake.import",
            dict(message=message, received_at=at.isoformat(), reason="同票客户明确限制"),
        )
        item = next(i for i in read(self.seller, "intake") if i["inquiry"] == self.uid)
        document = item["available"][-1]
        act(
            self.seller,
            "intake.confirm",
            edit(
                item,
                "按最新原文核实",
                documents=[document],
                choices=[choose("preference", "全程禁止中转", document)],
            ),
        )
        source = next(d for d in read(self.seller, "mail", object=self.uid) if d["document"] == document)
        review(self.seller, self.uid, source["id"], ["preference"], transfer_policy="no_transfer")
        self.q = row(self.seller, self.uid)
        self.attach("ABC")
        self.request()
        self.blocked()
        with principal(self.buyer.user) as a:
            coverage = workspace.page(a, {"inquiry": self.uid})["coverage"]
        self.assertEqual((coverage["pending"], coverage["total"]), (["B-29"], 1))
        for code in ("A-71", "B-29"):
            with self.assertRaises(Problem):
                self.check(code)
        associate(self.buyer, self.uid, "B-proof")
        self.check("B-29")
        self.respond("return")
        self.assertEqual([c["code"] for c in RateHelp.objects.get(pk=self.job).checks], ["B-29"])

    def test_unapproved_source_is_not_required_or_exposed(self):
        with self.settings(GX_HIDDEN={"MR-B.eml"}):
            self.request()
            self.attach("A")
            self.check("A-71")
            self.respond("return")
            self.assertEqual([x["code"] for x in RateHelp.objects.get(pk=self.job).checks], ["A-71"])

    def release(self, all_checked=False):
        self.attach("ABC")
        self.request()
        self.check("A-71")
        if all_checked:
            self.check("B-29")
        else:
            self.blocked()
        before = list(
            Event.objects.filter(kind="rate_check").order_by("id").values_list("id", "receipt_id")
        )
        self.respond("release")
        self.assertFalse(read(self.buyer, "work"))
        self.assertEqual(Job.objects.get(pk=self.job).state, "returned")
        self.assertEqual(
            before,
            list(Event.objects.filter(kind="rate_check").order_by("id").values_list("id", "receipt_id")),
        )
        self.assertFalse(any(o["verified"] for o in read(self.seller, "decisions")[0]["options"]))
        self.assertEqual(self.q, row(self.seller, self.uid))
        clock("12:15", 24, advance=True)

    def test_partial_release_redelivers_both_and_selects_the_originally_checked_one(self):
        self.release()
        before = Event.objects.filter(kind="rate_check").last()
        self.request()
        with self.assertRaises(Problem):
            self.check("A-71")
        self.blocked()
        self.check("B-29")
        delivery = self.finish()
        a = next(c for c in delivery.checks if c["code"] == "A-71")
        self.assertEqual(a["receipt"], str(before.receipt_id))
        data = edit(self.q, "按重新交齐的凭据选甲", link=a["link"])
        draft = act(
            self.seller,
            "draft.save",
            data | dict(sale="882", valid_before=clock("13:30", 25).isoformat()),
        )
        target = data | dict(draft=draft["object"], draft_version=draft["version"])
        with self.assertRaises(Problem):
            act(self.buyer, "buy.select", target)
        job = act(
            self.seller,
            "draft.submit",
            target | dict(to=self.buyer.pk, due_at=clock("12:48", 24).isoformat()),
        )
        accepted = act(
            self.buyer,
            "draft.respond",
            dict(id=job["object"], version=1, decision="accept", reason="只选指定稿"),
        )
        act(
            self.buyer,
            "buy.select",
            target | dict(review=job["object"], review_version=accepted["version"]),
        )
        self.assertEqual(Selection.objects.get().facts["draft"], draft["object"])
        self.assertEqual(self.neighbor, Demand.objects.values().get(reference="LC-185"))

    def test_full_release_can_be_explicitly_redelivered_once(self):
        self.release(True)
        before = Event.objects.filter(kind="rate_check").count()
        self.request()
        self.finish()
        self.assertEqual(before, Event.objects.filter(kind="rate_check").count())
        with self.assertRaises(Problem):
            self.request()

    def test_replacement_rechecks_and_old_preview_cannot_complete(self):
        self.release()
        self.request(self.people["chen"])
        self.check("B-29")
        self.blocked()
        self.check("A-71")
        with self.assertRaises(Problem):
            self.check("A-71")
        payload = self.response("return")
        ticket = perform(self.buyer, "buy.respond", "preview", {"data": payload})["ticket"]
        b = pricing(self.buyer, self.uid)["B-29"]
        act(
            self.buyer,
            "mail.unlink",
            dict(id=b["link"], version=b["link_version"], reason="回价归属有误"),
        )
        with self.assertRaises(Problem):
            perform(self.buyer, "buy.respond", "commit", dict(data=payload, ticket=ticket, key="old"))
        self.blocked()
        self.attach("B")
        self.blocked()
        self.check("B-29")
        self.finish()
