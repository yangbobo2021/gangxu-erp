# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Buyer authority, role handoff, invalidation, transaction and negative space."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch
from django.test import TestCase, TransactionTestCase, override_settings
from django.db import IntegrityError, connection, connections
from core.access import principal
from core.contracts import Problem
from core.models import Event, Job, Receipt
from dev.returned import returned, read, edit
from dev.scenario import seed, act, clock
from dev.journey import row
from modules.pricing.models import Draft
from modules.procurement.models import Selection
from modules.inquiry.models import Demand, Inquiry
from runtime import operations, tracking


class ReviewFixture:
    def prepare(self):
        self.p = seed()
        self.lin, self.buyer = self.p["lin"], self.p["zhou"]
        self.uid = returned(self.p)
        self.q = row(self.lin, self.uid)
        self.saved = {
            code: self.save(code, amount) for code, amount in (("A-71", "868"), ("B-29", "891.70"))
        }
        self.order = self.saved["B-29"] | dict(to=self.buyer.id, due_at=clock("12:50", 24).isoformat())
        self.before = list(Draft.objects.exclude(pk=self.order["draft"]).order_by("id").values())
        self.neighbor = Demand.objects.values().get(reference="LC-185")

    def save(self, code, amount):
        offer = next(r for r in read(self.lin, "compare", object=self.uid) if r["code"] == code)
        data = edit(self.q, "保留舱位条件", link=offer["link"])
        d = act(
            self.lin, "draft.save", data | dict(sale=amount, valid_before=clock("15:00", 27).isoformat())
        )
        return data | dict(draft=d["object"], draft_version=d["version"])

    def invite(self, data=None):
        sent = act(self.lin, "draft.submit", data or self.order)
        self.pk = sent["object"]
        return sent

    def respond(self, decision, person=None, reason="核对直飞依据"):
        job = Job.objects.get(pk=self.pk)
        return act(
            person or self.buyer,
            "draft.respond",
            dict(id=self.pk, version=job.version, decision=decision, reason=reason),
        )

    def accept(self):
        self.invite()
        answer = self.respond("accept")
        return self.saved["B-29"] | dict(review=self.pk, review_version=answer["version"])

    def decision(self, member):
        return read(member, "decisions", object=self.uid)[0]

    def preview(self, payload):
        with principal(self.buyer.user) as a:
            return operations.execute(a, "buy.select", "preview", dict(data=payload))["ticket"]

    def commit(self, data, ticket, key="attempt"):
        with principal(self.buyer.user) as a:
            return operations.execute(a, "buy.select", "commit", dict(data=data, ticket=ticket, key=key))


@override_settings(GX_MR_RATES=True)
class DraftReviewFlow(ReviewFixture, TestCase):
    def setUp(self):
        self.prepare()

    def test_invite_only_named_person_and_leave_every_other_draft_untouched(self):
        with self.assertRaises(Problem):
            act(self.buyer, "buy.select", self.saved["B-29"])
        with self.assertRaises(Problem):
            self.invite(self.order | dict(to=self.p["chen"].pk))
        self.invite()
        (work,) = read(self.buyer, "work")
        self.assertEqual(
            (work["kind"], work["owner"], work["pending"]), ("draft_review", "林悦", "周明")
        )
        self.assertEqual(self.decision(self.buyer)["state"], "offered")
        with self.assertRaises(Problem):
            self.invite()
        with self.assertRaises(Problem):
            self.respond("accept", self.p["chen"])
        with self.assertRaises(Problem):
            act(self.buyer, "buy.select", self.saved["B-29"] | dict(review=self.pk, review_version=1))
        self.respond("accept")
        self.assertEqual(Job.objects.get(pk=self.pk).owner, self.buyer)
        view = self.decision(self.lin)
        self.assertEqual(view["state"], "accepted")
        args = dict(review=self.pk, review_version=2)
        for payload in (
            self.saved["A-71"] | args,
            self.saved["B-29"],
            edit(self.q, "只选方案", link=self.order["link"]),
        ):
            with self.assertRaises(Problem):
                act(self.buyer, "buy.select", payload)
        p = self.saved["B-29"] | args
        ticket = self.preview(p)
        receipt = self.commit(p, ticket)
        self.assertEqual(receipt, self.commit(p, ticket))
        with self.assertRaises(Problem):
            self.commit(p, ticket, "different")
        self.assertEqual([e["kind"] for e in receipt["effects"]], ["selection", "draft", "draft_review"])
        self.assertEqual(Selection.objects.get().facts["draft"], self.order["draft"])
        self.assertEqual(Job.objects.get(pk=self.pk).state, "done")
        self.assertEqual(read(self.buyer, "work"), [])
        for user in (self.lin, self.buyer):
            d = self.decision(user)
            self.assertEqual(d["state"], "selected")
            self.assertEqual(d["review"]["receipt"], receipt["receipt"])
        self.assertEqual(
            self.before, list(Draft.objects.exclude(pk=self.order["draft"]).order_by("id").values())
        )
        self.assertEqual(row(self.lin, self.uid), self.q)
        self.assertFalse(self.q["replied_at"])
        self.assertEqual(self.neighbor, Demand.objects.values().get(reference="LC-185"))
        self.assertEqual(Receipt.objects.filter(action="buy.select").count(), 1)
        with self.assertRaises(Problem):
            act(self.buyer, "buy.select", edit(self.q, "替换", link=self.saved["A-71"]["link"]))

    def test_return_decline_and_resubmit_have_real_reasons(self):
        self.invite()
        self.respond("decline", reason="本次无法接手")
        self.assertEqual(self.decision(self.lin)["review"]["reason"], "本次无法接手")
        self.assertEqual(Job.objects.get(pk=self.pk).owner_id, self.lin.pk)
        prev = self.pk
        self.accept()
        self.assertNotEqual(prev, self.pk)
        self.respond("return", reason="需要直飞依据")
        self.assertEqual(self.decision(self.lin)["state"], "sentback")
        self.assertEqual(self.decision(self.lin)["review"]["reason"], "需要直飞依据")
        self.assertEqual(row(self.lin, self.uid), self.q)
        self.assertFalse(Selection.objects.exists())
        self.assertFalse(Draft.objects.filter(picked_at__isnull=False).exists())

    def test_maintenance_blocks_new_orders_but_allows_recovery_and_completion(self):
        with principal(self.lin.user) as a:
            ticket = operations.execute(a, "draft.submit", "preview", dict(data=self.order))["ticket"]
        with override_settings(GX_DRAFT_REVIEW_PAUSED=True):
            self.assertFalse(self.decision(self.lin)["accepting"])
            with principal(self.lin.user) as a:
                self.assertNotIn("draft.submit", operations.catalog(a, {})["actions"])
                with self.assertRaises(Problem):
                    operations.execute(
                        a, "draft.submit", "commit", dict(data=self.order, key="paused", ticket=ticket)
                    )
        payload = self.accept()
        with override_settings(GX_DRAFT_REVIEW_PAUSED=True):
            with self.assertRaises(Problem):
                act(self.buyer, "buy.select", self.saved["A-71"])
            act(self.buyer, "buy.select", payload)
            self.assertEqual(self.decision(self.lin)["state"], "selected")

    def test_sales_preview_before_handoff_cannot_quietly_replace_sent_draft(self):
        submit = edit(
            self.q,
            "保留客户偏好",
            link=self.order["link"],
            sale="909",
            valid_before=clock("12:00", 27).isoformat(),
        )
        with principal(self.lin.user) as a:
            ticket = operations.execute(a, "draft.save", "preview", dict(data=submit))["ticket"]
        self.invite()
        with principal(self.lin.user) as a, self.assertRaises(Problem):
            operations.execute(
                a, "draft.save", "commit", dict(data=submit, key="crossed", ticket=ticket)
            )
        self.assertEqual(self.decision(self.buyer)["state"], "offered")

    def test_newer_draft_does_not_redirect_selection(self):
        p = self.accept()
        ticket = self.preview(p)
        self.save("B-29", "892")
        self.assertEqual(self.decision(self.buyer)["state"], "stale")
        with self.assertRaises(Problem):
            self.commit(p, ticket)
        self.respond("recall", self.lin)
        self.assertFalse(Selection.objects.exists())
        with self.assertRaises(Problem):
            self.invite()

    def test_expiry_maintains_named_accountability(self):
        p = self.accept()
        ticket = self.preview(p)
        clock("12:51", 24, advance=True)
        tracking.tick("SHA-A")
        self.assertEqual(self.decision(self.lin)["state"], "stale")
        active = read(self.buyer, "work")[0]
        self.assertTrue(active["late"])
        self.assertEqual(active["escalation"], self.p["chen"].pk)
        self.assertEqual(self.decision(self.lin)["review"]["next_check"], active["next_check"])
        self.assertEqual(tracking.tick("SHA-A"), 0)
        with self.assertRaises(Problem):
            self.commit(p, ticket)
        self.respond("return")
        self.assertEqual(self.decision(self.lin)["state"], "sentback")

    def test_revocation_is_checked_again_even_with_preview(self):
        p = self.accept()
        ticket = self.preview(p)
        self.buyer.user.user_permissions.clear()
        with self.assertRaises(Problem):
            self.commit(p, ticket)
        self.assertEqual(self.decision(self.lin)["state"], "stale")
        self.respond("recall", self.lin)
        with self.assertRaises(Problem):
            act(self.buyer, "buy.select", self.saved["B-29"])

    def test_a_replacement_grant_cannot_reactivate_an_old_decision(self):
        p = self.accept()
        ticket = self.preview(p)
        grant = self.buyer.user.user_permissions.get()
        self.buyer.user.user_permissions.remove(grant)
        self.buyer.user.user_permissions.add(grant)
        with self.assertRaises(Problem):
            self.commit(p, ticket)
        self.assertEqual(self.decision(self.lin)["state"], "stale")
        tracking.tick("SHA-A")
        self.assertEqual(self.decision(self.lin)["state"], "sentback")
        self.assertEqual(Job.objects.get(pk=self.pk).owner_id, self.lin.pk)
        self.assertFalse(Selection.objects.exists())
        self.assertEqual(tracking.tick("SHA-A"), 0)
        self.invite()
        self.respond("accept")

    def test_audit_failure_rolls_back_job_draft_and_selection(self):
        p = self.accept()
        ticket = self.preview(p)
        create = Event.objects.create

        def fail(**kwargs):
            if kwargs["kind"] == "draft_review":
                raise IntegrityError("手动模拟写入失败")
            return create(**kwargs)

        with patch.object(Event.objects, "create", side_effect=fail), self.assertRaises(IntegrityError):
            self.commit(p, ticket)
        self.assertEqual(Job.objects.get(pk=self.pk).state, "accepted")
        self.assertFalse(Selection.objects.exists())
        self.assertFalse(Draft.objects.filter(picked_at__isnull=False).exists())
        self.assertFalse(Receipt.objects.filter(action="buy.select").exists())
        self.commit(p, ticket)

    def test_suspension_closes_decision_not_customer_obligation(self):
        p = self.accept()
        ticket = self.preview(p)
        act(
            self.p["chen"],
            "team.suspend",
            dict(member=self.buyer.id, substitute=self.p["chen"].id, reason="临时离岗"),
        )
        with self.assertRaises(Problem):
            self.commit(p, ticket)
        self.assertEqual(Job.objects.get(pk=self.pk).state, "returned")
        self.assertEqual(Job.objects.get(pk=self.pk).owner_id, self.lin.id)
        self.assertEqual(self.decision(self.lin)["state"], "sentback")
        self.assertEqual(Inquiry.objects.get(pk=self.uid).owner_id, self.lin.id)

    def test_correction_even_when_value_returns_does_not_revive_previous_order(self):
        payload = self.accept()
        ticket = self.preview(payload)
        for kg in ("256", "245"):
            q = row(self.lin, self.uid)
            act(self.lin, "inquiry.correct", edit(q, "核对新来件", gross_kg=kg, source="书面更正"))
            self.assertEqual(self.decision(self.buyer)["state"], "stale")
            with self.assertRaises(Problem):
                self.commit(payload, ticket)
        with self.assertRaises(Problem):
            self.preview(payload | dict(version=row(self.lin, self.uid)["version"]))
        self.respond("return")
        self.assertEqual(self.decision(self.lin)["state"], "sentback")
        self.assertFalse(Selection.objects.exists())

    def test_handover_of_customer_releases_old_authorization(self):
        payload = self.accept()
        ticket = self.preview(payload)
        successor = self.p["chen"]
        act(self.lin, "inquiry.assign", edit(self.q, "调整客户分工", to=successor.pk))
        act(successor, "inquiry.accept", edit(row(successor, self.uid), "接手客户"))
        job = Job.objects.get(pk=self.pk)
        self.assertEqual((job.owner_id, job.state), (successor.pk, "returned"))
        self.assertEqual(self.decision(successor)["state"], "sentback")
        self.assertEqual(read(self.lin, "decisions"), [])
        with self.assertRaises(Problem):
            self.commit(payload, ticket)

    def test_no_right_to_guess_review_or_to_substitute_for_named_reviewer(self):
        for due in (clock("12:10", 24), clock("14:01", 24), clock("18:00", 27)):
            with self.assertRaises(Problem):
                self.invite(self.order | dict(due_at=due.isoformat()))
        self.invite()
        self.assertEqual([r["name"] for r in self.decision(self.lin)["reviewers"]], ["周明"])
        for key in ("chen", "b", "su", "tang"):
            with principal(self.p[key].user) as a, self.assertRaises(Problem):
                operations.events(a, dict(kind="draft_review", object=self.pk))
        self.buyer.user.user_permissions.clear()
        with self.assertRaises(Problem):
            self.respond("accept")
        self.assertEqual(self.decision(self.lin)["state"], "stale")
        self.respond("decline")
        self.assertFalse(self.decision(self.lin)["reviewers"])

    def test_work_delivered_to_a_different_qualified_person_not_the_checker(self):
        other = self.p["chen"]
        other.user.user_permissions.add(self.buyer.user.user_permissions.get())
        self.invite(self.order | dict(to=other.pk))
        self.assertEqual(read(self.buyer, "work"), [])
        with self.assertRaises(Problem):
            self.respond("accept")
        self.respond("accept", other)
        self.assertEqual(self.decision(other)["state"], "accepted")
        self.assertEqual(self.decision(other)["checker"], "周明")
        payload = self.saved["B-29"] | dict(review=self.pk, review_version=2)
        with self.assertRaises(Problem):
            self.preview(payload)
        act(other, "buy.select", payload)
        self.assertEqual(self.decision(self.lin)["review"]["actor"], other.name)


@override_settings(GX_MR_RATES=True)
class ReviewRace(ReviewFixture, TransactionTestCase):
    def setUp(self):
        self.prepare()

    def race(self, left, right):
        barrier = Barrier(2, timeout=15)

        def run(fn):
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT pg_backend_pid()")
                    pid = cursor.fetchone()[0]
                barrier.wait()
                try:
                    return pid, fn()
                except Problem:
                    return pid, None
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            (one, result_one), (two, result_two) = list(pool.map(run, (left, right)))
        self.assertNotEqual(one, two)
        self.assertEqual(Selection.objects.count(), 1)
        self.assertEqual(Receipt.objects.filter(action="buy.select").count(), 1)
        self.assertEqual(Draft.objects.filter(picked_at__isnull=False).count(), 1)
        self.assertEqual(Event.objects.filter(kind="draft_review", object=self.pk, version=3).count(), 1)
        return result_one, result_two

    def test_same_key_from_two_connections_has_one_receipt(self):
        payload = self.accept()
        ticket = self.preview(payload)

        def submit():
            return self.commit(payload, ticket)

        left, right = self.race(submit, submit)
        self.assertTrue(left)
        self.assertEqual(left, right)

    def test_two_independent_confirmations_only_one_wins(self):
        payload = self.accept()
        first, second = self.preview(payload), self.preview(payload)
        results = self.race(
            lambda: self.commit(payload, first, "one"), lambda: self.commit(payload, second, "two")
        )
        self.assertEqual(results.count(None), 1)
        self.assertEqual(
            self.decision(self.lin)["review"]["receipt"], next(r["receipt"] for r in results if r)
        )
