# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Three real database connections with controlled slow proposals and explicit stop/expiry."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier, Event as Signal
from uuid import uuid4

from django.db import connections
from django.test import TestCase, TransactionTestCase
from django.utils import timezone

from core import access, queue
from core.contracts import Problem
from core.models import Run, Invocation, Event
from dev.scenario import act
from runtime import assistance, intake
from .test_adopt import pair, rows, setup, edit, choose
from .test_channel import Folder, message
from .doubles import Reply


def api(person, method, **body):
    with access.principal(person.user) as a:
        return getattr(assistance, method)(a, body)


def command(item=None, question="今天有哪些来件要处理？", **kw):
    return (
        dict(
            intent="work",
            window=str(uuid4()),
            scope="demand" if item else "overview",
            targets=[dict(id=item["id"], version=item["version"])] if item else [],
            key=uuid4().hex,
            question=question,
        )
        | kw
    )


def answer(*tasks):
    return {"goals": [{"part": f"Q{n}", "tasks": t.split()} for n, t in enumerate(tasks, 1)]}


class Runs(TestCase):
    def setUp(self):
        self.p = setup()
        self.su = self.p["su"]
        self.folder = Folder(pair().items[0])
        intake.collect("SHA-A", self.folder)
        self.item = rows(self.su)[0]

    def test_read_conflict_no_inquiry_target_and_wrong_window(self):
        req = command(self.item, "打开有分歧的原文，谁跟、还缺什么，先别登记。")
        before = Event.objects.count()
        started = api(self.su, "start", **req)
        job = Run.objects.get(pk=started["id"])
        self.assertIsNone(job.inquiry)
        self.assertEqual(job.scope["targets"][0]["id"], self.item["id"])
        core = Reply(answer("evidence open", "owner", "missing", "limit"))
        assistance.work_once(core)
        info = api(self.su, "progress", id=started["id"])
        self.assertEqual(info["state"], "ready")
        self.assertNotIn("he.cheng", core.last)
        self.assertNotIn("TOTAL:", core.last)
        content = str(info["result"])
        for literal in ["120", "125", "苏禾", "毛重"]:
            self.assertIn(literal, content)
        command_data = info["result"]["view"]
        self.assertEqual(len(command_data["anchors"]), 2)
        with self.assertRaises(Problem):
            api(self.su, "arrive", id=started["id"], window=str(uuid4()), observed=command_data)
        landed = api(self.su, "arrive", id=started["id"], window=req["window"], observed=command_data)
        self.assertEqual(landed["effect"], "view_only")
        self.assertEqual(Event.objects.count(), before)
        with self.assertRaises(Problem):
            api(self.p["lin"], "progress", id=started["id"])
        act(
            self.su,
            "intake.decide",
            edit(self.item, choices=[choose("cargo", "纸质笔记本", self.item["available"][0])]),
        )
        self.assertEqual(api(self.su, "progress", id=started["id"])["state"], "stale")
        with self.assertRaises(Problem):
            api(self.su, "arrive", id=started["id"], window=req["window"], observed=command_data)

    def test_cancel_and_alias_not_paid_again(self):
        request = command(self.item, "谁负责？")
        key = api(self.su, "start", **request)["id"]
        again = request | dict(key="repeat")
        self.assertEqual(api(self.su, "start", **again)["id"], key)
        self.assertEqual(api(self.su, "stop", id=key)["state"], "stopped")
        self.assertEqual(api(self.su, "start", **again)["id"], key)
        with self.assertRaises(Problem):
            api(self.su, "start", **(again | dict(question="新问题")))
        self.assertFalse(assistance.work_once(Reply(answer("owner"))))
        self.assertEqual(Invocation.objects.count(), 0)
        self.assertNotEqual(api(self.p["lin"], "start", **request)["id"], key)

    def test_partial_coverage_and_rejection_of_combined_work(self):
        req = command(self.item, "谁负责，打开原件")
        key = api(self.su, "start", **req)["id"]
        assistance.work_once(Reply(answer("owner")))
        result = api(self.su, "progress", id=key)["result"]
        self.assertTrue(result["gaps"])
        self.assertIsNone(result["view"])
        self.folder.items.append(message("询价 LC-999", "空运 78 kg"))
        intake.collect("SHA-A", self.folder)
        targets = [dict(id=x["id"], version=x["version"]) for x in rows(self.su)]
        key = api(
            self.su, "start", **command(scope="demand", targets=targets, question="一起向供应商询价")
        )["id"]
        assistance.work_once(Reply(answer("joint")))
        result = api(self.su, "progress", id=key)["result"]
        self.assertIn("未开放", str(result))
        self.assertIsNone(result["view"])
        self.assertEqual(len(rows(self.su)), 2)

    def test_request_permission_rechecked_and_old_landing_expires(self):
        req = command(self.item, "打开原件")
        key = api(self.su, "start", **req)["id"]
        assistance.work_once(Reply(answer("open evidence")))
        data = api(self.su, "progress", id=key)["result"]["view"]
        Run.objects.filter(pk=key).update(finished=timezone.now() - timedelta(hours=1))
        with self.assertRaises(Problem):
            api(self.su, "arrive", id=key, window=req["window"], observed=data)
        lost = api(self.su, "start", **command())["id"]
        queue.claim()
        Run.objects.filter(pk=lost).update(started=timezone.now() - timedelta(minutes=5))
        self.assertFalse(assistance.work_once(Reply(answer("work"))))
        self.assertEqual(Run.objects.get(pk=lost).state, "unknown")


class Parallel(TransactionTestCase):
    def test_progress_and_stop_do_not_wait_for_slow_provider(self):
        people = setup()
        person = people["su"]
        intake.collect("SHA-A", Folder(pair().items[0], message("询价 LC-325", "PVG 到 FRA，28 kg")))
        items = rows(person)
        reqs = [command(), *[command(x, "谁负责？") for x in items]]
        ids = [api(person, "start", **r)["id"] for r in reqs]
        self.assertEqual(len(set(ids)), 3)
        barrier, release = Barrier(4), Signal()

        class Slow(Reply):
            def propose(self, skill, context):
                barrier.wait(timeout=20)
                if not release.wait(20):
                    raise TimeoutError()
                return super().propose(skill, context)

        def worker():
            try:
                return assistance.work_once(Slow(answer("owner")))
            finally:
                connections.close_all()

        with ThreadPoolExecutor(3) as pool:
            workers = [pool.submit(worker) for _ in ids]
            try:
                barrier.wait(timeout=20)
                self.assertEqual(api(person, "start", **(reqs[1] | dict(key="duplicate")))["id"], ids[1])
                for key in ids:
                    self.assertEqual(api(person, "progress", id=key)["state"], "running")
                self.assertEqual(api(person, "stop", id=ids[1])["state"], "stopping")
            finally:
                release.set()
            self.assertTrue(all(f.result() for f in workers))
        self.assertEqual(Run.objects.count(), 3)
        self.assertEqual(Invocation.objects.count(), 3)
        self.assertEqual(Run.objects.get(pk=ids[1]).state, "stopped")
        self.assertFalse(Run.objects.get(pk=ids[1]).result)
        self.assertEqual(Run.objects.filter(state="ready").count(), 2)
