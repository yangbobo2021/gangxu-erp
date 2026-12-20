# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from django.test import TestCase

from dev.journey import row
from dev.scenario import clock, seed
from .transfer import hard_limit, incoming, policy, read, revised


class RestorePreference(TestCase):
    def test_return_to_earlier_terms_is_not_a_route_segment(self):
        people = seed()
        uid, _ = revised(people)
        hard_limit(people, uid)
        clock("12:32", advance=True)
        phrase = "现回到之前的约定，允许中转，直飞优先"
        link = incoming(people["lin"], uid, f"LC-184 {phrase}。", at="12:31")
        policy(people["lin"], uid, link, phrase, "prefer_direct")
        facts = row(people["lin"], uid)
        self.assertEqual(facts["transfer_policy"], "prefer_direct")
        self.assertFalse(facts["holds"])
        offers = read(people["zhou"], uid, "compare")
        self.assertEqual({r["code"] for r in offers if r["eligible"]}, {"A-71", "B-29"})
        self.assertFalse(any(r["checked"] or r["selected"] for r in offers))
