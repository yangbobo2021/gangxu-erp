# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""A zero subtotal never negates live duties. Distinguish a denied tool from a scoped answer."""

from django.test import TestCase

from .test_channel import setup, message, Folder
from .test_mr_runs import answer, command, api
from .doubles import Reply
from runtime import assistance, intake


class WorkCounts(TestCase):
    def test_empty_subset_and_real_work_in_one_answer(self):
        p = setup()
        intake.collect("SHA-A", Folder(message("询价 GH-421"), message("询价 DL-640")))
        job = api(p["su"], "start", **command(question="核对在办事项和超时情况"))
        self.assertTrue(assistance.work_once(Reply(answer("work owner next late"))))
        result = api(p["su"], "progress", id=job["id"])["result"]
        self.assertEqual(result["total"], 2)
        actual = {c["kind"]: c["lines"] for c in result["cards"]}
        self.assertEqual(len(actual["work"]), 2)
        self.assertIn("苏禾", str(actual["owner"]))
        self.assertIn("超时", str(actual["late"]))
        self.assertNotIn("没有匹配的在办事项", str(result))


class DatedAmendment(TestCase):
    def setUp(self):
        from .test_adopt import pair
        from .test_mr_evidence import receive, finish_identity

        self.people = setup()
        intake.configure("SHA-A", enabled=True, model=False)
        self.feed = pair()
        self.uid = receive(self.people, self.feed)
        finish_identity(self.people, self.uid)

    def apply_date(self, statement):
        from .test_adopt import rows, edit, choose
        from dev.scenario import act
        from dev.journey import row

        seller = self.people["lin"]
        self.feed.items.append(message("Re: LC-184", "LC-184 货好改到 2026-12-28 17:00。" + statement))
        intake.collect("SHA-A", self.feed)
        item = rows(seller)[0]
        act(
            seller,
            "intake.confirm",
            edit(
                item,
                documents=item["available"],
                for_pricing=["ready_at"],
                choices=[choose("ready_at", "2026-12-28T17:00:00+08:00", item["available"][0])],
            ),
        )
        return row(seller, self.uid)

    def test_same_service_is_not_a_pricing_stop(self):
        from core.models import Job
        from core.contracts import Problem
        from dev.journey import row
        from dev.scenario import act, clock
        from .test_adopt import edit

        seller, buyer = self.people["lin"], self.people["zhou"]
        q = row(seller, self.uid)
        request = act(seller, "buy.request", edit(q, to=buyer.id, due_at=clock("15:00").isoformat()))
        uid = request["object"]

        def answer(decision):
            return act(
                buyer,
                "buy.respond",
                dict(
                    id=uid,
                    version=Job.objects.get(pk=uid).version,
                    decision=decision,
                    reason="核对依据变化",
                ),
            )

        answer("accept")
        updated = self.apply_date("机场到机场服务不变，原件数、重量、航线均不变。")
        self.assertNotEqual(q["basis"], updated["basis"])
        self.assertFalse(updated["holds"] or updated["missing"])
        self.assertEqual(q["checks"]["service"], updated["checks"]["service"])
        with self.assertRaises(Problem):
            answer("return")
        answer("release")
        self.assertEqual(Job.objects.get(pk=uid).state, "returned")
        act(seller, "buy.request", edit(updated, to=buyer.id, due_at=clock("16:00").isoformat()))

    def test_unresolved_material_change_is_a_field_not_a_pricing_instruction(self):
        q = self.apply_date("毛重调整为 175 kg。")
        self.assertEqual(q["holds"][0]["fields"], ["gross_kg"])
        self.assertEqual(q["gross_kg"], "125.000")

    def test_resuming_requires_a_distinct_later_confirmation(self):
        from .test_adopt import rows, edit
        from dev.journey import row, review
        from dev.scenario import act
        from core.contracts import Problem

        seller = self.people["lin"]

        def associate(statement):
            self.feed.items.append(message("Re: LC-184", "LC-184 " + statement))
            intake.collect("SHA-A", self.feed)
            item = rows(seller)[0]
            act(seller, "intake.confirm", edit(item, documents=item["available"], choices=[]))
            return next(m["id"] for m in rows(seller, "mail", object=self.uid) if statement in m["body"])

        pending = associate("更新情况另行确认。")
        with self.assertRaises(Problem):
            review(seller, self.uid, pending, [], resume_pricing=True)
        newer = associate("请继续核价，仍按机场到机场。")
        q = row(seller, self.uid)
        self.assertEqual([h["link"] for h in q["holds"]], [pending])
        review(seller, self.uid, newer, [], resume_pricing=True)
        self.assertFalse(row(seller, self.uid)["holds"])

    def test_transfer_in_a_date_change_cannot_disappear_if_model_is_off(self):
        q = self.apply_date("此票全程禁止中转。")
        self.assertIn("preference", q["holds"][0]["fields"])
