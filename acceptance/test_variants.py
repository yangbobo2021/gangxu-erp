# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Public alternatives to the reference journey. These are not the reviewer's withheld cases."""

from django.test import TestCase, override_settings
from core.access import principal
from core.contracts import Problem
from core.models import Receipt, Event
from dev.journey import apply_limit, checkpoint, make_drafts, offered, review, row
from dev.scenario import act, attach, clock, seed
from modules.pricing.models import Draft
from runtime.operations import execute, identity, query


@override_settings(GX_HIDDEN=set())
class Alternatives(TestCase):
    def setUp(self):
        self.people = seed()
        self.buyer, self.seller = self.people["zhou"], self.people["lin"]

    def read(self, uid, topic="compare"):
        with principal(self.buyer.user) as a:
            return query(a, {"topic": topic, "object": uid})["rows"]

    def choose(self, uid, d):
        return {
            "id": uid,
            "version": row(self.buyer, uid)["version"],
            "draft": d["id"],
            "draft_version": d["version"],
            "link": d["link"],
            "reason": "只选乙",
        }

    def alternative(self, codes):
        uid, other = offered(self.people, ordered=(14, 8, 9))
        neighbor = row(self.seller, other)
        make_drafts(self.people, uid, codes=codes)
        clock("11:30", advance=True)
        doc = attach(self.seller, uid, 10)["object"]
        clock("11:40", advance=True)
        review(self.seller, uid, doc, ["gross_kg"], {"gross_kg": "245"})
        make_drafts(self.people, uid, codes=codes)
        apply_limit(self.people, uid)
        self.assertEqual([r["code"] for r in self.read(uid) if r["eligible"]], ["A-72"])
        clock("12:09", advance=True)
        attach(self.buyer, uid, 12)
        self.assertEqual({r["code"] for r in self.read(uid) if r["eligible"]}, set(codes))
        make_drafts(self.people, uid, codes=codes)
        a, b = sorted(
            (d for d in self.read(uid, "drafts") if d["current"]),
            key=lambda d: d["code"],
        )
        self.assertEqual((a["code"], b["code"]), ("A-72", "B-29"))
        old = list(Draft.objects.exclude(pk=b["id"]).order_by("pk").values())
        self.assertEqual(len(old), 5)
        before = Receipt.objects.count()
        decision = act(self.buyer, "buy.select", self.choose(uid, b))
        self.assertEqual(Receipt.objects.count(), before + 1)
        self.assertEqual(
            [e["object"] for e in decision["effects"] if e["kind"] == "draft"],
            [b["id"]],
        )
        self.assertEqual(old, list(Draft.objects.exclude(pk=b["id"]).order_by("pk").values()))
        self.assertEqual(row(self.seller, other), neighbor)
        self.assertEqual([r["id"] for r in self.read(uid, "drafts") if r["selected"]], [b["id"]])

    def test_only_b_when_a_created_first(self):
        self.alternative(("A-72", "B-29"))

    def test_only_b_when_b_created_first(self):
        self.alternative(("B-29", "A-72"))

    def test_return_to_preference_does_not_restore_old_confirmation(self):
        uid, _ = checkpoint(self.people, "revised")
        b = next(d for d in self.read(uid, "drafts") if d["code"] == "B-29" and d["current"])
        payload = self.choose(uid, b)
        with principal(self.buyer.user) as a:
            preview = execute(a, "buy.select", "preview", {"data": payload})
        initial = row(self.seller, uid)
        apply_limit(self.people, uid)
        blocked = row(self.seller, uid)
        clock("12:15", advance=True)
        original = attach(self.seller, uid, 15)["object"]
        review(
            self.seller,
            uid,
            original,
            ["preference"],
            {"preference": "回到之前的直达优先，也可以比较中转方案"},
            transfer_policy="prefer_direct",
            resolution="客户明确取消全程禁转",
        )
        restored = row(self.seller, uid)
        self.assertEqual(initial["transfer_policy"], restored["transfer_policy"])
        self.assertEqual(blocked["transfer_policy"], "no_transfer")
        self.assertLess(initial["basis"], blocked["basis"])
        self.assertLess(blocked["basis"], restored["basis"])
        self.assertEqual({r["code"] for r in self.read(uid) if r["eligible"]}, {"A-71", "B-29"})
        self.assertFalse(any(r["checked"] for r in self.read(uid)))
        before = Receipt.objects.count()
        with principal(self.buyer.user) as a, self.assertRaises(Problem):
            execute(
                a,
                "buy.select",
                "commit",
                {"data": payload, "ticket": preview["ticket"], "key": "stale"},
            )
        self.assertEqual(Receipt.objects.count(), before)
        self.assertFalse(Draft.objects.filter(picked_at__isnull=False).exists())

    def test_limited_wording_requires_clarification(self):
        uid, _ = checkpoint(self.people, "revised")
        clock("12:00", advance=True)
        letter = attach(self.seller, uid, 16)["object"]
        patch = {"preference": "到德国以前货不能换飞机"}
        for policy in ("no_transfer", "prefer_direct"):
            with self.assertRaises(Problem):
                review(
                    self.seller,
                    uid,
                    letter,
                    ["preference"],
                    patch,
                    transfer_policy=policy,
                    resolution="核对原话",
                )
        review(
            self.seller,
            uid,
            letter,
            ["preference"],
            patch,
            transfer_policy="clarify",
            resolution="待客户澄清经停、同号换机和区段",
        )
        self.assertEqual(row(self.seller, uid)["transfer_policy"], "clarify")
        self.assertFalse(any(r["eligible"] for r in self.read(uid)))

    def test_practice_stops_on_one_selected_draft(self):
        uid, _ = checkpoint(self.people, "selected")
        self.assertEqual(
            [(d["code"], d["profit"]) for d in self.read(uid, "drafts") if d["selected"]],
            [("B-29", "162.00")],
        )
        self.assertEqual(Receipt.objects.filter(action="buy.select").count(), 1)
        self.assertEqual(Event.objects.filter(kind="selection").count(), 1)


class Availability(TestCase):
    def test_supplement_and_replacements_never_arrive_early(self):
        people = seed()
        uid, _ = checkpoint(people, "restricted")

        def sources(role):
            with principal(people[role].user) as a:
                return {int(s["name"][:2]) for s in identity(a)["sources"]}

        self.assertEqual(sources("chen"), set(range(1, 12)))
        self.assertEqual(sources("zhou"), {7, 8, 9})
        with self.assertRaises(Problem):
            attach(people["zhou"], uid, 12)
        clock("12:09", advance=True)
        self.assertEqual(sources("zhou"), {7, 8, 9, 12})
        self.assertNotIn(12, sources("lin"))
        clock("12:20", advance=True)
        self.assertEqual(sources("chen"), set(range(1, 13)))
