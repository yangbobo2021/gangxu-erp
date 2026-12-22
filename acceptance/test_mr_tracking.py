# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Time belongs to the business matter, not an open page, a reminder, or the reader."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from django.db import connections
from django.test import TestCase, TransactionTestCase

from core.contracts import Problem
from core.models import Event, Job, Team
from dev.scenario import act, clock, seed
from dev.journey import row, offered, make_drafts
from runtime import intake, tracking
from .test_channel import setup, Folder, message
from .test_adopt import edit, manual, pair, rows


def work(person):
    return rows(person, "work")


def calls():
    return Event.objects.filter(kind="review", team_id="SHA-A")


class Timing(TestCase):
    def setUp(self):
        self.p = setup()
        self.su, self.lin = self.p["su"], self.p["lin"]
        Team.objects.filter(pk="SHA-A").update(exercise_at=clock("09:10"))
        intake.collect("SHA-A", pair())

    def test_exact_check_reassignment_deadline_and_only_one_clock(self):
        clock("09:29:59", advance=True)
        self.assertEqual(tracking.tick("SHA-A"), 0)
        clock("09:30", advance=True)
        self.assertEqual(tracking.tick("SHA-A"), 1)
        self.assertEqual(tracking.tick("SHA-A"), 0)
        task = work(self.su)[0]
        self.assertEqual(task["next_check"], clock("10:00").isoformat())
        self.assertEqual(task["level"], "提醒")
        result = act(self.su, "intake.confirm", manual(rows(self.su)[0], self.lin))
        self.assertEqual(len(work(self.su)), 1)
        uid = result["object"]
        self.assertEqual(tracking.tick("SHA-A"), 0)
        self.assertEqual(work(self.lin)[0]["pending"], self.lin.name)
        act(self.lin, "inquiry.decline", edit(row(self.lin, uid)))
        self.assertFalse(work(self.lin))
        act(self.su, "inquiry.assign", edit(row(self.su, uid), to=self.lin.pk))
        act(self.lin, "inquiry.accept", edit(row(self.lin, uid)))
        self.assertFalse(work(self.su))
        clock("11:01", advance=True)
        tracking.tick("SHA-A")
        task = work(self.lin)[0]
        self.assertEqual(task["due_at"], clock("11:00").isoformat())
        self.assertEqual((task["level"], task["owner"]), ("升级", self.lin.name))
        self.assertEqual(work(self.p["chen"])[0]["owner"], self.lin.name)
        self.assertEqual(tracking.tick("SHA-A"), 0)
        self.assertFalse(calls().filter(after__owner_id=self.su.id, after__level="升级").exists())

    def test_recovery_and_user_wait(self):
        act(self.su, "intake.wait", edit(rows(self.su)[0], next_check=clock("10:35").isoformat()))
        clock("10:00", advance=True)
        self.assertEqual(tracking.tick("SHA-A"), 0)
        clock("10:35", advance=True)
        with (
            patch("core.access.delivery.publish", side_effect=InterruptedError),
            self.assertRaises(InterruptedError),
        ):
            tracking.tick("SHA-A")
        self.assertFalse(calls().exists())
        tracking.tick("SHA-A")
        self.assertEqual(work(self.su)[0]["next_check"], clock("11:00").isoformat())
        self.assertEqual(calls().count(), 1)

    def test_source_arrives_and_restricted_resolution_stops_reminders(self):
        first = pair()
        first.items.append(message("账单 FX-453", "账单 invoice USD 449"))
        first.fail = {"3"}
        intake.collect("SHA-A", first)
        clock("09:13", advance=True)
        tracking.tick("SHA-A")
        self.assertIn("gap", {x["kind"] for x in work(self.su)})
        first.fail = set()
        intake.collect("SHA-A", first)
        xu = self.p["xu"]
        self.assertNotIn("449", str(work(self.su)))
        self.assertNotIn("gap", {x["kind"] for x in work(self.su)})
        act(xu, "intake.resolve", edit(rows(xu)[0], evidence="核对原始票据，无本票待办"))
        with self.assertRaises(Problem):
            act(self.su, "intake.resolve", edit(rows(self.su)[0], evidence="直接归档"))
        clock("13:00", advance=True)
        tracking.tick("SHA-A")
        self.assertFalse(work(xu))
        self.assertNotIn("449", str(work(self.p["chen"])))


class SameTime(TransactionTestCase):
    def test_two_independent_connections(self):
        people = setup()
        intake.collect("SHA-A", Folder(message("询价 HE-516", "空运询价 HE-516")))
        barrier = Barrier(2)

        def check():
            try:
                barrier.wait(timeout=10)
                return tracking.tick("SHA-A")
            finally:
                connections.close_all()

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(lambda _: check(), [1, 2])), [0, 1])
        self.assertEqual(calls().count(), 1)
        self.assertEqual(len(work(people["su"])), 1)


class Help(TestCase):
    def setUp(self):
        self.p = seed()
        self.uid, self.other = offered(self.p)
        self.lin, self.buy = self.p["lin"], self.p["zhou"]
        self.request = edit(row(self.lin, self.uid), to=self.buy.id, due_at=clock("12:00").isoformat())
        self.pk = act(self.lin, "buy.request", self.request)["object"]

    def apply(self, decision):
        job = Job.objects.get(pk=self.pk)
        return act(
            self.buy,
            "buy.respond",
            dict(id=self.pk, version=job.version, decision=decision, reason="逐一核实"),
        )

    def test_handoff_requires_real_receipts_and_protects_client_owner(self):
        with self.assertRaises(Problem):
            act(self.lin, "buy.request", self.request)
        self.assertEqual(Job.objects.get(pk=self.pk).owner_id, self.lin.id)
        with self.assertRaises(Problem):
            make_drafts(self.p, self.uid)
        self.apply("accept")
        self.assertEqual(Job.objects.get(pk=self.pk).owner_id, self.buy.id)
        with self.assertRaises(Problem):
            self.apply("return")
        make_drafts(self.p, self.uid)
        self.apply("return")
        self.assertFalse(work(self.buy))
        self.assertEqual(row(self.lin, self.uid)["owner_id"], self.lin.id)
        self.assertEqual(work(self.lin)[0]["purpose"], "承诺反馈")
        self.assertEqual(len(Event.objects.get(kind="help", version=3).after["checks"]), 2)

    def test_refusal_and_suspension(self):
        self.apply("decline")
        self.assertFalse(work(self.buy))
        self.pk = act(self.lin, "buy.request", self.request)["object"]
        self.apply("accept")
        act(
            self.p["chen"],
            "team.suspend",
            dict(member=self.buy.id, substitute=self.p["chen"].id, reason="采购离岗"),
        )
        self.assertEqual(Job.objects.get(pk=self.pk).owner_id, self.p["chen"].id)
        self.assertEqual(row(self.lin, self.uid)["owner_id"], self.lin.id)
