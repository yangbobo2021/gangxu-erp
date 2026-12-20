# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""The transfer condition binds actual checks, drafts and selections, including replay."""

from django.test import TestCase

from core.access import principal
from core.contracts import Problem
from core.models import Receipt
from dev.journey import make_drafts, row
from dev.scenario import act, clock, seed
from modules.parties.models import Contact
from runtime.operations import events, execute, original
from .transfer import alternative, detach, hard_limit, incoming, policy, proof, read, revised


class PurchaseBasis(TestCase):
    def setUp(self):
        self.people = seed()
        self.buyer = self.people["zhou"]
        self.owner = self.people["lin"]
        self.uid, self.other = revised(self.people)
        self.other_before = row(self.owner, self.other)
        make_drafts(self.people, self.uid)
        self.old = self.drafts()
        self.source = hard_limit(self.people, self.uid)

    def offers(self, topic="compare"):
        return {r["code"]: r for r in read(self.buyer, self.uid, topic)}

    def drafts(self):
        return read(self.owner, self.uid, "drafts")

    def data(self, r):
        return {
            "id": self.uid,
            "version": row(self.owner, self.uid)["version"],
            "link": r["link"],
            "reason": "按本次来件核对",
        }

    def confirm(self, uid, data, name="buy.check", who="zhou"):
        person = self.people[who]
        with principal(person.user) as a:
            preview = execute(a, name, "preview", {"data": data})

        def commit():
            with principal(person.user) as actor:
                return execute(
                    actor, name, "commit", {"data": data, "ticket": preview["ticket"], "key": uid}
                )

        return commit

    def test_scope_same_price_different_service_and_only_exact_proof(self):
        offers = self.offers()
        self.assertEqual(offers["A-71"]["transfer"], "需要中转")
        self.assertIn("缺直飞证明", offers["B-29"]["transfer"])
        self.assertIn("原货量", "".join(offers["C-03"]["issues"]))
        self.assertFalse(any(r["applicable"] for r in self.offers("rates").values()))
        self.assertFalse(any(d["current"] for d in self.drafts()))
        count = Receipt.objects.count()
        for offer in offers.values():
            for action in ("buy.check", "buy.select", "draft.save"):
                with self.subTest(code=offer["code"], action=action), self.assertRaises(Problem):
                    data = self.data(offer)
                    if action == "draft.save":
                        data.update(sale="911", valid_before=clock("16:00", 15).isoformat())
                    act(self.owner if action == "draft.save" else self.buyer, action, data)
        self.assertEqual(Receipt.objects.count(), count)
        link = proof(self.buyer, self.uid)
        self.assertEqual(set(self.offers()), set(offers))
        alt = alternative(self.buyer, self.uid)
        rates = self.offers()
        self.assertEqual((rates["A-911"]["cost"], rates["A-911"]["days"]), ("632.50", 4))
        self.assertEqual(alt, rates["A-911"]["link"])
        self.assertFalse(rates["A-71"]["eligible"])
        b = rates["B-29"]
        self.assertEqual(b["cost"], "706.00")
        self.assertEqual(b["transfer_sources"][0]["link"], link)
        self.assertEqual(b["reply_revision"], 1)
        self.assertFalse(b["checked"] or b["selected"])
        with self.assertRaises(Problem):
            act(self.buyer, "buy.select", self.data(b))
        self.assertEqual(self.other_before, row(self.owner, self.other))

    def test_check_relink_selection_and_receipt_replay(self):
        baseline = self.offers()["A-71"]
        link = proof(self.buyer, self.uid)
        b = self.offers()["B-29"]
        first = self.confirm("old", self.data(b))
        detach(self.buyer, link)
        with self.assertRaises(Problem):
            first()
        self.assertEqual(link, proof(self.buyer, self.uid))
        with self.assertRaises(Problem):
            first()
        current = self.offers()["B-29"]
        self.assertEqual(current["reply_revision"], 3)
        self.assertNotEqual(current["binding"], b["binding"])
        take = self.confirm("new", self.data(current))
        checked = take()
        count = Receipt.objects.count()
        self.assertEqual(checked, take())
        self.assertEqual(count, Receipt.objects.count())
        self.assertEqual(self.offers()["A-71"], baseline)
        make_drafts(self.people, self.uid, codes=("B-29",))
        draft = next(d for d in self.drafts() if d["current"])
        self.assertEqual((draft["profit"], draft["cost"]), ("162.00", "706.00"))
        self.assertIn("全程禁止中转", draft["customer_text"])
        self.assertIn("未确认", draft["customer_text"])
        for word in ("706.00", "Birch", "B-29", "采购", "毛利", link):
            self.assertNotIn(word, draft["customer_text"])
        select = self.confirm(
            "only",
            self.data(b) | {"draft": draft["id"], "draft_version": draft["version"]},
            "buy.select",
        )
        result = select()
        self.assertEqual(result, select())
        self.assertEqual([e["object"] for e in result["effects"]], [self.uid, draft["id"]])
        self.assertEqual([d["id"] for d in self.drafts() if d["selected"]], [draft["id"]])
        with principal(self.buyer.user) as a:
            sha = original(a, link, 0)[2]
            for kind, uid in (
                ("selection", self.uid),
                ("rate_check", b["link"]),
                ("draft", draft["id"]),
            ):
                event = events(a, {"kind": kind, "object": uid})["events"][-1]
                source = event["after"]["transfer_sources"][0]
                self.assertEqual((source["link"], source["link_version"], source["sha"]), (link, 3, sha))
                self.assertEqual(event["after"]["requirement"], self.source)
                self.assertEqual(
                    event["receipt"], (checked if kind == "rate_check" else result)["receipt"]
                )
        with principal(self.people["tang"].user) as a, self.assertRaises(Problem):
            original(a, link, 0)
        detach(self.buyer, link, 3)
        self.assertFalse(any(d["current"] or d["selected"] for d in self.drafts()))
        with self.assertRaises(Problem):
            act(self.buyer, "buy.check", self.data(b))
        proof(self.buyer, self.uid)
        self.assertFalse(self.offers()["B-29"]["checked"])
        self.assertFalse(any(d["current"] for d in self.drafts()))
        clock("12:30", advance=True)
        quote = "现允许中转，优先直达"
        relaxed = incoming(self.owner, self.uid, "LC-184 " + quote, at="12:29")
        policy(self.owner, self.uid, relaxed, quote, "prefer_direct")
        self.assertEqual({r["code"] for r in self.offers().values() if r["eligible"]}, {"A-71", "B-29"})
        self.assertFalse(any(r["checked"] or r["selected"] for r in self.offers().values()))
        self.assertFalse(any(d["current"] for d in self.drafts()))
        self.assertEqual(self.other_before, row(self.owner, self.other))
        self.assertTrue(
            {d["id"]: d["customer_text"] for d in self.old}.items()
            <= {d["id"]: d["customer_text"] for d in self.drafts()}.items()
        )

    def test_mismatched_sender_parent_terms_quantity_or_route_and_revocation(self):
        valid = proof(self.buyer, self.uid)
        stored = next(d for d in read(self.buyer, self.uid, "mail") if d["id"] == valid)
        self.assertTrue(stored["reply_to"])
        body = stored["body"]
        detach(self.buyer, valid)
        for change in [
            {"sender": "rates@unverified.example"},
            {"parent": "<different@other.example>"},
            {"parent": None},
            {"subject": "Re: B-28"},
            {"at": "10:01"},
            *[
                {"body": body.replace(k, v)}
                for k, v in (
                    ("LC-184", "LC-185"),
                    ("245.0", "244"),
                    ("15 cartons", "16 cartons"),
                    ("1.300", "1.31"),
                    ("FRA", "CDG"),
                    ("B-29", "B-129"),
                    ("unchanged", "pending"),
                    ("nonstop service", "service with one stop"),
                    ("transfers or stops", "a guarantee"),
                )
            ],
        ]:
            with self.subTest(change=change):
                bad = proof(self.buyer, self.uid, **change)
                self.assertEqual(len(self.offers()), 3)
                self.assertFalse(self.offers()["B-29"]["eligible"])
                detach(self.buyer, bad)
        self.assertEqual(proof(self.buyer, self.uid), valid)
        actionable = self.confirm("revoked", self.data(self.offers()["B-29"]))
        Contact.objects.filter(account__code="A-017").update(roles=["inquire"])
        with self.assertRaises(Problem):
            actionable()
        self.assertFalse(self.offers()["B-29"]["eligible"])
        self.assertFalse(Receipt.objects.filter(key="revoked").exists())

    def test_duplicate_or_contradictory_proofs_and_charge_limits(self):
        proof(self.buyer, self.uid)
        make_drafts(self.people, self.uid, codes=("B-29",))
        before = self.offers()["B-29"]
        self.assertTrue(before["checked"])
        correction = proof(self.buyer, self.uid, body="Service requires a change of aircraft.")
        self.assertFalse(self.offers()["B-29"]["eligible"])
        detach(self.buyer, correction)
        self.assertFalse(self.offers()["B-29"]["checked"])
        self.assertFalse(any(d["current"] for d in self.drafts()))
        wrong = alternative(self.buyer, self.uid, reference="LC-185")
        self.assertFalse(self.offers()["A-911"]["eligible"])
        detach(self.buyer, wrong)
        alternative(self.buyer, self.uid, addendum=" Connecting flights only.")
        self.assertFalse(self.offers()["A-911"]["eligible"])
        clock("18:00", 15, advance=True)
        self.assertFalse(self.offers()["B-29"]["eligible"])
