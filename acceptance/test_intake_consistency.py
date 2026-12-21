# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Corroborate effects by independent reads, two actual connections and interrupted writes."""

from concurrent.futures import ThreadPoolExecutor
from email import message_from_bytes, policy
from threading import Barrier
from unittest.mock import patch

from django.db import connections
from django.test import TestCase, TransactionTestCase, override_settings

from core import delivery
from core.contracts import Problem
from core.models import Event, Followup, Job, Receipt
from dev.scenario import act, attach, clock, FIXTURES
from modules.inquiry.models import Inquiry
from modules.mailroom.models import Link, Reading
from runtime import intake
from .test_adopt import choose, edit, manual, pair, perform, rows, Timeline
from .test_channel import message, setup


def intent(person, data):
    preview = perform(person, "intake.confirm", "preview", {"data": data})
    return {"ticket": preview["ticket"], "data": data, "key": "designated"}


def submit(person, request):
    return perform(person, "intake.confirm", "commit", request)


class Concurrent(TransactionTestCase):
    def setUp(self):
        self.people = setup()
        self.su, self.lin = self.people["su"], self.people["lin"]
        intake.collect("SHA-A", pair())
        self.req = intent(self.su, manual(rows(self.su)[0], self.lin))

    def test_independent_requests_recovery_and_identical_replay(self):
        entered = Barrier(2, timeout=8)

        def attempt(key):
            try:
                entered.wait()
                return submit(self.su, self.req | {"key": key})
            except Problem:
                return None
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(attempt, ["north", "south"]))
        self.assertEqual(results.count(None), 1)
        saved = Receipt.objects.get(team_id="SHA-A", action="intake.confirm")
        self.assertIn(saved.result, results)
        request = self.req | {"key": saved.key}
        self.assertEqual(submit(self.su, request), saved.result)
        with self.assertRaises(Problem):
            submit(self.su, request | {"data": request["data"] | {"reason": "新意图"}})
        self.assertEqual(Inquiry.objects.filter(team_id="SHA-A").count(), 1)
        self.assertEqual(Link.objects.count(), 2)
        self.assertEqual(Event.objects.filter(receipt=saved).count(), 4)

    def test_failure_after_first_event_rolls_back_whole_decision(self):
        old = delivery.publish

        def stop(event):
            if event.kind == "link":
                raise RuntimeError("事务中断")
            old(event)

        with patch.object(delivery, "publish", stop), self.assertRaises(RuntimeError):
            submit(self.su, self.req)
        self.assertEqual(Link.objects.count(), 0)
        self.assertFalse(Inquiry.objects.filter(team_id="SHA-A").exists())
        self.assertFalse(Receipt.objects.filter(action="intake.confirm").exists())
        self.assertEqual(len(rows(self.su)[0]["available"]), 2)
        self.assertEqual(Job.objects.get().version, 2)
        self.assertTrue(submit(self.su, self.req)["receipt"])


class Boundary(TestCase):
    def setUp(self):
        self.people = setup()
        self.su, self.lin = self.people["su"], self.people["lin"]
        self.folder = pair()

    def test_nested_bill_restricted_despite_forwarded_cover_letter(self):
        inner = message_from_bytes(message("结算", "账单 PVG-937 合计 98719"), policy=policy.SMTP)
        forwarded = message("补件 LC-184", "请查收", parts=[(inner, {})])
        intake.collect("SHA-A", Timeline(forwarded))
        self.assertEqual([r.state for r in Reading.objects.all()], ["isolated"])
        self.assertEqual(rows(self.su), [])
        self.assertEqual(len(rows(self.people["xu"])), 1)

    def test_same_customer_two_requests_independent_clauses_only_one_adopted(self):
        other = [
            message("LC-236", "浦东到法兰克福 纸质笔记本，15 箱，机场到机场，直达优先。"),
            message("LC-236", "毛重125 kg，1.3 方，2026-12-29 09:00 货好。"),
        ]
        self.folder.items.extend(other)
        intake.collect("SHA-A", self.folder)

        def by_ref():
            return {r["reference"]: r for r in rows(self.su)}

        self.assertEqual(set(by_ref()), {"LC-184", "LC-236"})
        for row in by_ref().values():
            act(self.su, "intake.confirm", manual(row, self.lin))
        self.folder.items.append(
            message("两项更正", "LC-184 毛重改为 245 kg。LC-236 货好改为 2026-12-31 10:00。")
        )
        intake.collect("SHA-A", self.folder)
        records = by_ref()
        b = records["LC-236"]
        a = records["LC-184"]
        self.assertTrue(a["current"]["holds"] and b["current"]["holds"])
        self.assertEqual(set(a["draft"]["suggestions"]), {"gross_kg"})
        self.assertEqual(set(b["draft"]["suggestions"]), {"ready_at"})
        doc = a["available"][0]
        amendment = edit(a, documents=[doc], choices=[choose("gross_kg", "245", doc)])
        act(self.su, "intake.confirm", amendment)
        self.assertEqual(by_ref()["LC-184"]["current"]["gross_kg"], "245.000")
        self.assertEqual(by_ref()["LC-236"], b)
        self.assertEqual(Inquiry.objects.get(team_id="SHA-B").gross_kg, 77)

    def test_unrecognized_and_unrelated_fields_do_not_become_instructions(self):
        self.folder.items.append(
            message("LC-184", "仅更正，LC-184 毛重改为 245 kg。\n> LC-236 毛重 321 kg")
        )
        intake.collect("SHA-A", self.folder)
        row = rows(self.su)[0]
        self.assertEqual(row["draft"]["suggestions"]["gross_kg"]["value"], "245")
        self.assertNotIn("321", [x["value"] for x in row["draft"]["options"]])
        self.assertEqual(len(rows(self.su)), 1)
        data = manual(row, self.lin)
        with self.assertRaises(Problem):
            act(self.su, "intake.confirm", data)

    def test_office_reassignment_invalidates_old_confirmation_without_clock_reset(self):
        intake.collect("SHA-A", self.folder)
        before = rows(self.su)[0]
        request = intent(self.su, manual(before, self.lin))
        lead = self.people["chen"]
        act(lead, "team.suspend", dict(member=self.su.id, substitute=lead.id, reason="离岗交接"))
        for call in (lambda: submit(self.su, request), lambda: rows(self.su)):
            with self.assertRaises(Problem):
                call()
        row = rows(lead)[0]
        self.assertEqual(row["owner_id"], lead.id)
        self.assertEqual(row["due_at"], before["due_at"])
        self.assertEqual(rows(lead, "coverage")[0]["duty"], lead.name)
        self.assertFalse(Inquiry.objects.filter(team_id="SHA-A").exists())

    def test_first_substantive_response_clock_with_explicitly_allowed_historical_evidence(self):
        intake.configure("SHA-A", enabled=True, model=False)
        intake.collect("SHA-A", self.folder)
        act(self.su, "intake.confirm", manual(rows(self.su)[0], self.lin))
        row = rows(self.su)[0]["current"]
        self.assertFalse(row["replied_at"])
        clock("10:40", advance=True)
        with self.assertRaises(Problem):
            attach(self.su, row["id"], 6)
        with override_settings(GX_HISTORICAL_REPLIES={next(FIXTURES.glob("06-*.eml")).name}):
            with self.assertRaises(Problem):
                attach(self.su, row["id"], 1)
            link = attach(self.su, row["id"], 6)["object"]
        act(self.su, "inquiry.reply", edit(row, link=link, promise_due=clock("14:00").isoformat()))
        q = rows(self.su)[0]["current"]
        self.assertEqual(q["response_minutes"], dict(before=90, after=10, total=100))
        while delivery.one():
            pass
        follow = Followup.objects.get(team_id="SHA-A")
        self.assertEqual((follow.owner, follow.due_at), (self.su, clock("14:00")))
