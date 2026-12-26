# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Independent expectations for the boundary between mail, sales and existing procurement."""

from django.test import TestCase, override_settings

from core.access import principal
from core.contracts import Problem
from dev.journey import row
from dev.scenario import act, clock, seed
from modules.inquiry.models import Inquiry
from modules.mailroom.models import Arrival
from runtime import intake, tracking, workspace
from .test_adopt import Timeline, edit, manual, pair
from .test_channel import message
from .test_mr_evidence import SAME_USE


def screen(person, view=workspace.intake, **scope):
    with principal(person.user) as actor:
        return view(actor, scope)


@override_settings(GX_MR_RATES=True)
class DutyToSales(TestCase):
    def setUp(self):
        self.people = seed({})
        self.su, self.lin = (self.people[key] for key in ("su", "lin"))
        intake.configure("SHA-A", enabled=True, model=False)
        self.original, self.follow = pair().items
        self.other = message("询价 LC-185", "请单独核对 LC-185，6 箱印刷品，60 kg。")

    def test_wait_and_duplicate_poll_do_not_replace_the_follow_up_clock(self):
        box = Timeline(self.original)
        intake.collect("SHA-A", box)
        before = screen(self.su)["item"]
        self.assertEqual((before["owner"], before["due_at"]), ("苏禾", clock("11:00").isoformat()))
        self.assertTrue(before["draft"]["differences"]["gross_kg"]["unresolved"])
        with self.assertRaises(Problem):
            act(self.su, "intake.confirm", manual(before, self.lin))
        act(self.su, "intake.wait", edit(before, next_check=clock("10:41").isoformat()))
        intake.collect("SHA-A", box)
        self.assertEqual(Arrival.objects.count(), 1)
        self.assertFalse(Inquiry.objects.filter(team_id="SHA-A").exists())
        clock("10:41", advance=True)
        self.assertEqual(tracking.tick("SHA-A"), 1)
        self.assertEqual(tracking.tick("SHA-A"), 0)
        view = screen(self.su)
        item, card = view["item"], view["records"][0]
        self.assertEqual(card["state"], "waiting")
        self.assertGreater(card["next_check"], clock("10:41").isoformat())
        self.assertEqual(card["next_check"], item["schedule"]["next_check"])
        self.assertEqual(card["due_at"], before["due_at"])
        self.assertTrue(item["schedule"]["receipt"])

    def test_decline_reoffer_and_explicit_accept_keep_the_same_customer_deadline(self):
        box = Timeline(self.original, self.other, self.follow)
        intake.collect("SHA-A", box)
        opening = screen(self.su)
        first = opening["item"]
        self.assertEqual(first["reference"], "LC-184")
        neighbor = opening["records"][1]
        invitation = manual(first, self.lin) | dict(for_pricing=SAME_USE)
        uid = act(self.su, "intake.confirm", invitation)["object"]
        invite = screen(self.lin)["item"]
        self.assertEqual((invite["owner"], invite["pending"]), ("苏禾", "林悦"))
        act(self.lin, "inquiry.decline", edit(invite["current"]) | {"reason": "交接内容待核"})
        back = screen(self.su, item=first["id"])
        self.assertEqual((back["item"]["owner"], back["item"]["pending"]), ("苏禾", None))
        self.assertEqual(back["events"][-1]["reason"], "交接内容待核")
        act(self.su, "inquiry.assign", edit(row(self.su, uid), to=self.lin.id))
        with self.assertRaises(Problem):
            act(self.lin, "inquiry.accept", edit(invite["current"]))
        act(self.lin, "inquiry.accept", edit(row(self.lin, uid)))
        owned = screen(self.lin, item=first["id"])["item"]
        self.assertEqual(owned["schedule"]["owner_id"], self.lin.pk)
        self.assertEqual(owned["schedule"]["due_at"], first["due_at"])
        self.assertEqual(owned["current"]["missing"], ["preference"])
        self.assertFalse(owned["current"]["replied_at"])
        view = screen(self.lin, workspace.page, inquiry=uid)
        origin = next(doc for doc in view["docs"] if doc["document"] == first["available"][0])
        self.assertEqual(view["unverified"], {origin["id"]: ["preference"]})
        self.assertFalse(view["party"]["confirmed"])
        for person in (self.su, self.people["zhou"]):
            self.assertFalse(screen(person, workspace.page, inquiry=uid)["unverified"])
        self.assertEqual(screen(self.su)["records"][0], neighbor)
