# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""A fixed proposal port exercises authority, single use, revalidation and handover."""

from django.test import TestCase, override_settings
from core.agent import Answer
from core.access import principal
from core.contracts import Problem
from core.models import Run, Invocation, Receipt
from dev.scenario import seed, act, clock
from dev.returned import returned
from runtime import assistance, intake
from modules.procurement.models import Method


class Fixed:
    name = "test"

    def __init__(self, answers, intercept=None):
        self.answers = list(answers)
        self.calls = []
        self.intercept = intercept

    def propose(self, skill, context):
        self.calls.append((skill.tool, context))
        if self.intercept:
            self.intercept()
        return Answer(self.answers.pop(0), {"core": "test", "tokens": 12})


@override_settings(GX_MR_RATES=True)
class Prepare(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.p = seed()
        cls.uid = returned(cls.p)
        cls.lin, cls.buyer = cls.p["lin"], cls.p["zhou"]
        intake.configure("SHA-A", enabled=True, model=True, reason="仅核验虚构委托")

    def grant(self, member, enable=True):
        act(
            member,
            "work.delegate",
            dict(
                until=clock("13:10", 24) if enable else None,
                automatic=False,
                reason="限时准备本人负责的内部工作",
            ),
        )

    def begin(self, member, question="核实乙的补充证明能否用于这批货", key="one"):
        from runtime import preparation

        with principal(member.user) as a:
            return preparation.start(a, dict(inquiry=self.uid, question=question, key=key))

    def result(self, member, pk):
        from runtime import preparation

        with principal(member.user) as a:
            return preparation.progress(a, dict(id=pk))

    def test_verified_source_chosen_by_the_agent_then_second_step_and_no_write(self):
        self.grant(self.buyer)
        before = Receipt.objects.count()
        first = self.begin(self.buyer)
        self.assertEqual(self.begin(self.buyer, key="two")["id"], first["id"])
        port = Fixed(
            [
                dict(intent="inspect", sources=["rate.original"], codes=["B-29"]),
                dict(conclusion="verified", citations=["rate.original"], focus="B-29"),
            ]
        )
        self.assertTrue(assistance.work_once(port))
        self.assertNotIn("matches", str(port.calls[0]))
        self.assertEqual(self.result(self.buyer, first["id"])["state"], "queued")
        self.assertTrue(assistance.work_once(port))
        result = self.result(self.buyer, first["id"])
        self.assertIn("matches", str(port.calls[1]))
        self.assertEqual(result["state"], "ready")
        self.assertIn("批次相符", result["result"]["text"])
        self.assertEqual(Receipt.objects.count(), before)
        self.assertEqual(result["tokens"], 24)
        self.assertFalse(assistance.work_once(port))
        with self.assertRaises(Problem):
            self.result(self.lin, first["id"])

    def test_member_can_cancel_or_revoke_between_reads(self):
        with self.assertRaises(Problem):
            self.begin(self.buyer)
        self.grant(self.buyer)
        item = self.begin(self.buyer)
        port = Fixed([dict(intent="inspect", sources=["rate.original"], codes=[])])
        assistance.work_once(port)
        self.grant(self.buyer, False)
        assistance.work_once(port)
        self.assertEqual(len(port.calls), 1)
        self.assertNotIn("result", self.result(self.buyer, item["id"]))
        self.assertEqual(Invocation.objects.count(), 1)

    def test_unavailable_source_cannot_be_used_by_this_person(self):
        self.grant(self.lin)
        first = self.begin(self.lin)
        port = Fixed([dict(intent="inspect", sources=["rate.original"], codes=[])])
        assistance.work_once(port)
        self.assertNotIn("rate.original", port.calls[0][1]["sources"])
        self.assertFalse(assistance.work_once(port))
        self.assertNotEqual(self.result(self.lin, first["id"])["state"], "ready")

    def test_user_receives_a_candidate_only_and_updates_by_a_separate_confirmation(self):
        self.grant(self.lin)
        first = self.begin(self.lin, "以后岚川普货请周明")
        port = Fixed([dict(intent="remember", person="周明", span="以后岚川普货请周明")])
        assistance.work_once(port)
        result = self.result(self.lin, first["id"])
        self.assertEqual(result["state"], "ready")
        self.assertEqual(result["result"]["action"], "buy.method")
        self.assertFalse(Method.objects.exists())
        act(self.lin, "buy.method", result["result"]["data"])
        self.assertEqual(Method.objects.get().person_id, self.buyer.pk)

    def test_late_model_does_not_overwrite_a_personal_decision(self):
        self.grant(self.buyer)
        first = self.begin(self.buyer)

        def stop():
            from runtime import preparation

            with principal(self.buyer.user) as a:
                preparation.stop(a, dict(id=first["id"]))

        port = Fixed([dict(intent="inspect", sources=["rate.original"])], stop)
        assistance.work_once(port)
        self.assertNotIn("result", self.result(self.buyer, first["id"]))
        self.assertEqual(Run.objects.get().state, "stopped")
        self.assertFalse(assistance.work_once(port))
