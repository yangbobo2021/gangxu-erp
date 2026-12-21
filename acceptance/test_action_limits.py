# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""A restriction is not a request for work. Never trade it for an operator handoff."""

from django.test import TestCase

from core.models import Receipt
from runtime import cowork
from . import test_cowork


class LimitOnProposal(TestCase):
    setUp = test_cowork.Collaboration.setUp
    use = test_cowork.Collaboration.use
    ask = test_cowork.Collaboration.ask

    def submit(self, goals, **extras):
        job, reply = self.ask(
            {"goals": goals, "tab": "compare", **extras},
            "".join(g["part"] for g in goals),
            "limit",
        )
        self.assertEqual(reply.calls, 1)
        self.assertEqual(Receipt.objects.count(), self.before)
        return job

    def test_restriction_is_not_an_unanswered_request(self):
        job = self.submit(
            [
                {"part": "请把本票采购成本并排列出", "tasks": ["compare"]},
                {"part": "取舍留给我", "limit": "no_execution"},
                {"part": "另外帮我申请授信", "tasks": ["unsupported"]},
            ]
        )
        self.assertEqual(job["state"], "ready")
        result = job["result"]
        self.assertIn("627.60", str(result["cards"]))
        boundary = next(c for c in result["cards"] if c["part"] == "取舍留给我")
        self.assertIn("未选用", str(boundary))
        self.assertNotIn("交由", str(boundary))
        outside = [c["part"] for c in result["cards"] if c["kind"] == "unsupported"]
        self.assertEqual(outside, ["另外帮我申请授信"])
        self.assertIsNone(result["view"]["working"])

    def test_keep_draft_precedes_proposed_prefill(self):
        job = self.submit(
            [
                {"part": "看看 B-29 报 913 美元的依据", "tasks": ["compare", "prefill"]},
                {"part": "别往表里填", "tasks": [], "limit": "keep_draft"},
            ],
            prefill_code="B-29",
            sale="913",
        )
        self.assertEqual(job["state"], "ready")
        self.assertIsNone(job["result"]["view"]["working"])
        self.assertIn("未改动", str(job["result"]["cards"]))
        self.assertIn("627.60", str(job["result"]["cards"]))

    def test_keep_draft_preserves_manual_edit_and_does_not_read_bad_amount(self):
        first, _ = self.ask()
        view = first["result"]["view"]
        ready = self.use(cowork.land, {"id": first["id"], "observed": view})
        edited = view | {"working": view["working"] | {"sale": "904.10"}}
        self.use(
            cowork.sync,
            {
                "inquiry": self.uid,
                "revision": ready["revision"],
                "basis": ready["basis"],
                "view": edited,
            },
        )
        job = self.submit(
            [
                {"part": "把我填的金额读一下", "tasks": ["readback", "prefill"]},
                {"part": "什么都不要改", "limit": "keep_draft"},
            ],
            sale={"extra": 888},
            prefill_code="A-71",
        )
        self.assertEqual(job["state"], "ready")
        self.assertEqual(job["result"]["view"]["working"], edited["working"])
        self.assertIn("904.10", str(job["result"]["cards"]))

    def test_empty_goal_is_not_a_limit(self):
        self.assertEqual(self.submit([{"part": "谁在跟", "tasks": []}])["state"], "failed")
