# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""A periodic check is not the action a colleague said they would take."""

from django.test import TestCase

from core.models import Event
from dev.scenario import act, clock, seed
from modules.inquiry.models import Inquiry
from runtime import intake, tracking
from .test_adopt import Timeline, edit, pair, rows
from .test_channel import message
from .test_three_desk import screen


class FollowThrough(TestCase):
    def setUp(self):
        people = seed({})
        self.su, self.lin = people["su"], people["lin"]
        intake.configure("SHA-A", enabled=True, model=False)
        first, self.reply = pair().items
        self.box = Timeline(first, message("询价 LC-185", "另票 LC-185，6 箱。"))
        intake.collect("SHA-A", self.box)
        self.first, self.other = screen(self.su)["records"]
        act(self.su, "intake.wait", edit(self.first, next_check=clock("10:32").isoformat()))

    def test_leave_closed_and_return_after_check_then_reschedule(self):
        early = screen(self.su)
        self.assertEqual(early["item"]["reference"], "LC-185")
        clock("10:32", advance=True)
        # The user must see their due work even when a worker hasn't run yet.
        before = screen(self.su)
        self.assertEqual(before["item"]["id"], self.first["id"])
        self.assertTrue(before["records"][0]["follow_due"])
        tracking.tick("SHA-A")
        self.assertEqual(tracking.tick("SHA-A"), 0)
        view = screen(self.su)
        card = view["records"][0]
        live = next(row for row in rows(self.su, "work") if row["id"] == self.first["id"])
        for place in (card, live, view["item"]["schedule"]):
            self.assertEqual(place["follow_at"], clock("10:32").isoformat())
            self.assertTrue(place["follow_due"])
            self.assertEqual(place["next_check"], clock("11:00").isoformat())
            self.assertEqual(place["due_at"], self.first["due_at"])
        event = Event.objects.get(kind="review", object="demand:" + card["id"])
        self.assertEqual(view["checks"][0]["receipt"], str(event.receipt_id))
        self.assertFalse(rows(self.lin, "work"))
        self.assertFalse(screen(self.lin, item=card["id"])["checks"])
        self.assertFalse(Inquiry.objects.filter(team_id="SHA-A").exists())
        act(self.su, "intake.wait", edit(card, next_check=clock("10:53").isoformat()))
        latest = screen(self.su, item=card["id"])
        self.assertFalse(latest["item"]["schedule"]["follow_due"])
        self.assertEqual(latest["item"]["schedule"]["next_check"], clock("10:53").isoformat())
        self.assertEqual(latest["checks"], view["checks"])
        clock("10:53", advance=True)
        tracking.tick("SHA-A")
        self.assertEqual(len(screen(self.su)["checks"]), 2)

    def test_reply_replaces_wait_but_not_the_original_deadline(self):
        clock("10:32", advance=True)
        tracking.tick("SHA-A")
        self.box.items.append(self.reply)
        intake.collect("SHA-A", self.box)
        view = screen(self.su, item=self.first["id"])
        current = view["item"]
        self.assertEqual(current["state"], "open")
        self.assertFalse(current["schedule"]["follow_due"])
        self.assertIsNone(current["schedule"]["follow_at"])
        self.assertEqual(current["due_at"], self.first["due_at"])
        self.assertEqual(view["checks"][0]["at"], clock("10:32").isoformat())
        self.assertEqual(
            next(r for r in view["records"] if r["id"] == self.other["id"])["version"],
            self.other["version"],
        )
