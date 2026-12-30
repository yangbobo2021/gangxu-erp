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

    def test_release_private_filter_and_one_round_do_not_implicitly_choose_a_colleague(self):
        self.grant(self.lin)
        port = Fixed(
            [
                dict(intent="filter", codes=["B-29"]),
                dict(intent="request", codes=["B-29"]),
                dict(intent="private"),
            ]
        )
        results = []
        for i, q in enumerate(("只看乙", "这次只核乙", "先别交给周明")):
            first = self.begin(self.lin, q, f"q{i}")
            assistance.work_once(port)
            results.append(self.result(self.lin, first["id"])["result"])
        self.assertEqual(results[0]["links"], results[1]["targets"])
        self.assertIsNone(results[1]["to"])
        self.assertFalse(results[1]["available"])  # Already delivered
        self.assertEqual(results[2]["kind"], "private")
        self.assertFalse(Method.objects.exists())

    def test_method_links_only_the_actual_signed_confirmation_and_survives_replay(self):
        from runtime import operations, preparation

        self.grant(self.lin)
        first = self.begin(self.lin, "以后岚川普货请周明")
        assistance.work_once(Fixed([dict(intent="remember", person="周明", span="以后岚川普货请周明")]))
        body = dict(data=self.result(self.lin, first["id"])["result"]["data"], preparation=first["id"])
        with principal(self.lin.user) as a:
            preview = operations.execute(a, "buy.method", "preview", body)
            self.assertFalse(Method.objects.exists())
            payload = body | dict(ticket=preview["ticket"], key="once-only")
            with self.assertRaises(Problem):
                operations.execute(
                    a, "buy.method", "commit", payload | dict(data=body["data"] | dict(maximum="100"))
                )
            rec = operations.execute(a, "buy.method", "commit", payload)
            self.assertEqual(rec, operations.execute(a, "buy.method", "commit", payload))
            self.assertEqual(
                preparation.latest(a, dict(inquiry=self.uid))["landing"]["receipt"], rec["receipt"]
            )
        self.assertEqual(Method.objects.get().version, 1)

    def test_proactive_return_uses_recipient_only_cannot_be_used_after_takeover(self):
        from runtime import preparation
        from modules.procurement.models import RateHelp

        h = next(
            x
            for x in RateHelp.objects.filter(inquiry=self.uid)
            if x.basis == max(RateHelp.objects.values_list("basis", flat=True))
        )
        receipt = Receipt.objects.get(
            action="buy.respond", result__object=str(h.pk), result__version=3
        ).result
        with principal(self.buyer.user) as a:
            preparation.react(a, receipt)
            self.assertFalse(Run.objects.exists())
        act(
            self.lin,
            "work.delegate",
            dict(until=clock("13:00", 24), automatic=True, reason="仅限本票准备"),
        )
        with principal(self.buyer.user) as a:
            preparation.react(a, receipt)
            preparation.react(a, receipt)
        job = Run.objects.get()
        self.assertEqual(job.actor_id, self.lin.pk)
        self.assertNotIn("周明", job.request["question"])
        self.grant(self.lin, False)
        core = Fixed([])
        assistance.work_once(core)
        self.assertFalse(core.calls)
        self.assertEqual(self.result(self.lin, job.pk)["state"], "stale")

    def test_same_key_after_changed_authority_cannot_create_another_call_or_leak(self):
        self.grant(self.lin)
        first = self.begin(self.lin)
        self.grant(self.lin)
        with self.assertRaises(Problem):
            self.begin(self.lin)
        self.assertNotIn("question", self.result(self.lin, first["id"]))
        Run.objects.update(state="unknown")
        with self.assertRaises(Problem):
            self.begin(self.lin, "再查实际成本", key="other")
        self.assertEqual(Run.objects.count(), 1)

    def test_sales_proof_gap_is_specific_and_safe_even_if_model_overstates_result(self):
        self.grant(self.lin)
        first = self.begin(self.lin, "给采购写一段话，乙是否已有适用于这票的直飞依据？")
        port = Fixed(
            [
                dict(intent="inspect", codes=["B-29"], sources=["rate.conditions"]),
                dict(conclusion="verified", citations=["rate.conditions"], focus="B-29"),
            ]
        )
        assistance.work_once(port)
        assistance.work_once(port)
        final = self.result(self.lin, first["id"])
        self.assertEqual(final["state"], "failed")
        self.assertNotIn("result", final)
        note = final["checked"][0]
        self.assertEqual(note["state"], "gap")
        self.assertIn("B-29", note["summary"])
        self.assertIn("采购", note["summary"])
        self.assertNotIn("MR-B-proof", str(final))
        self.grant(self.lin, False)
        self.assertNotIn("checked", self.result(self.lin, first["id"]))

    def test_verified_comparison_can_be_explicitly_reused_after_saving_the_chosen_draft(self):
        from dev.returned import edit, read
        from dev.journey import row
        from runtime import operations

        self.grant(self.lin)
        first = self.begin(self.lin, "比较本次成本和时效，准备一份送选说明")
        port = Fixed(
            [
                dict(intent="inspect", sources=["rate.linked"]),
                dict(conclusion="verified", citations=["rate.linked"], focus="B-29", alternative="A-71"),
            ]
        )
        assistance.work_once(port)
        assistance.work_once(port)
        text = self.result(self.lin, first["id"])["result"]["text"]
        self.assertIn("73.50", text)
        self.assertIn("快 2 天", text)
        rates = read(self.lin, "compare", object=self.uid)
        link = next(r["link"] for r in rates if r["code"] == "B-29")
        q = row(self.lin, self.uid)
        d = act(
            self.lin,
            "draft.save",
            edit(q, "匹配客户偏好", sale="812", valid_before=clock("16:00", 27), link=link),
        )
        self.assertEqual(self.result(self.lin, first["id"])["result"]["text"], text)
        data = edit(
            q,
            text,
            link=link,
            draft=d["object"],
            draft_version=d["version"],
            to=self.buyer.pk,
            due_at=clock("12:50", 24),
        )
        body = dict(data=data, preparation=first["id"])
        with principal(self.lin.user) as a:
            preview = operations.execute(a, "draft.submit", "preview", body)
            rec = operations.execute(
                a, "draft.submit", "commit", body | dict(key="one-result", ticket=preview["ticket"])
            )
        self.assertEqual(self.result(self.lin, first["id"])["landing"]["receipt"], rec["receipt"])

    def test_an_unchecked_route_comparison_is_not_an_attested_cost(self):
        from modules.procurement.api import facts

        items = [
            dict(code="X1", checked=False, eligible=True),
            dict(code="X2", checked=False, eligible=True),
        ]
        evidence = [dict(source="rate.linked", value=dict(items=items))]
        with self.assertRaises(Problem):
            facts.explain("X2", "X1", evidence)
        evidence.append(dict(source="rate.conditions", value=dict(items=items)))
        self.assertNotIn("USD", facts.explain("X2", "X1", evidence))
        with self.assertRaises(Problem):
            facts.explain("X2", "X3", evidence)

    def test_original_and_linked_offer_can_explain_unchecked_terms_without_cost(self):
        from modules.procurement.api import facts

        transit = dict(code="W", checked=False, eligible=True, transfer="需要中转")
        other = transit | dict(code="S", transfer="缺直飞证明")
        evidence = [
            dict(source="rate.linked", value=dict(items=[transit, other])),
            dict(source="rate.original", value=dict(items=[dict(code="S", matches=False)])),
        ]
        answer = facts.explain("S", "W", evidence)
        self.assertIn("需要中转", answer)
        self.assertNotIn("USD", answer)
        with self.assertRaises(Problem):
            facts.explain("S", "X", evidence)
