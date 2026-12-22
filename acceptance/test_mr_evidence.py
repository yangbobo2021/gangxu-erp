# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Reusing an explicit human decision is optional and never grants commercial authority."""

from django.test import TestCase

from core.contracts import Problem
from core.models import Event
from dev.journey import row, review
from dev.scenario import act
from modules.inquiry.models import Inquiry
from runtime import intake
from .test_adopt import setup, pair, edit, manual, rows, perform, choose, message

SAME_USE = ["route", "service", "cargo", "boxes", "gross_kg", "volume_cbm", "ready_at"]


def receive(people, folder):
    intake.collect("SHA-A", folder)
    su, lin = people["su"], people["lin"]
    item = rows(su)[0]
    payload = manual(item, lin) | {"for_pricing": SAME_USE}
    result = act(su, "intake.confirm", payload)
    uid = result["object"]
    act(lin, "inquiry.accept", edit(row(lin, uid)))
    return uid


def finish_identity(people, uid):
    lin = people["lin"]
    origin = next(x for x in rows(lin, "mail", object=uid) if x["category"] == "client")
    act(lin, "party.confirm", dict(inquiry=uid, link=origin["id"], reason="按原件核对付款依据"))
    review(lin, uid, origin["id"], ["preference"])


def amend(people, uid, amount):
    lin = people["lin"]
    item = next(x for x in rows(lin) if x["inquiry"] == uid)
    selected = item["available"]
    return act(
        lin,
        "intake.confirm",
        edit(
            item,
            documents=selected,
            for_pricing=["gross_kg"],
            choices=[choose("gross_kg", str(amount), selected[-1])],
        ),
    )


class Evidence(TestCase):
    def setUp(self):
        self.p = setup()
        self.su = self.p["su"]
        self.lin = self.p["lin"]
        self.folder = pair()
        intake.configure("SHA-A", enabled=True, model=False)
        intake.collect("SHA-A", self.folder)

    def test_grounding_is_optional_specific_and_signed(self):
        item = rows(self.su)[0]
        payload = manual(item, self.lin)
        preview = perform(
            self.su, "intake.confirm", "preview", {"data": payload | {"for_pricing": SAME_USE}}
        )
        self.assertEqual(preview["impact"]["remaining"], ["preference"])
        weight = next(x for x in preview["impact"]["reuse"] if x["field"] == "gross_kg")
        self.assertEqual(
            (weight["actor"], weight["unit"], weight["document"]),
            (self.su.pk, "kg", item["available"][-1]),
        )
        self.assertFalse(Inquiry.objects.filter(team_id="SHA-A").exists())
        with self.assertRaises(Problem):
            perform(
                self.su,
                "intake.confirm",
                "commit",
                dict(data=payload, ticket=preview["ticket"], key="switch"),
            )
        with self.assertRaises(Problem):
            act(self.su, "intake.confirm", payload | {"for_pricing": ["preference"]})
        uid = receive(self.p, self.folder)
        q = row(self.lin, uid)
        self.assertEqual(q["missing"], ["preference"])
        self.assertFalse(rows(self.lin, "party", object=uid)[0]["confirmed"])
        self.assertEqual(q["checks"]["gross_kg"]["position"], "body")
        self.assertEqual(q["checks"]["gross_kg"]["actor"], self.su.id)
        finish_identity(self.p, uid)
        self.assertFalse(row(self.lin, uid)["missing"])
        self.folder.items.append(message("LC-184 补件", "LC-184 毛重更正为 138 kg。"))
        intake.collect("SHA-A", self.folder)
        self.assertTrue(row(self.lin, uid)["holds"])
        amend(self.p, uid, 138)
        q = row(self.lin, uid)
        self.assertEqual(q["gross_kg"], "138.000")
        self.assertFalse(q["holds"] or q["missing"])
        self.assertEqual(q["checks"]["gross_kg"]["actor"], self.lin.id)
        link = q["checks"]["gross_kg"]["link"]
        act(self.lin, "mail.unlink", {"id": link, "version": 1, "reason": "归属有误"})
        self.assertIn("gross_kg", row(self.lin, uid)["missing"])
        self.assertTrue(
            Event.objects.filter(kind="inquiry", object=uid, after__gross_kg="125.000").exists()
        )

    def test_a_handwritten_substitute_cannot_become_confirmed_without_text(self):
        data = manual(rows(self.su)[0], self.lin)
        data["choices"][2]["value"] = "彩色笔记本"
        with self.assertRaises(Problem):
            act(self.su, "intake.confirm", data | {"for_pricing": ["cargo"]})
        uid = act(self.su, "intake.confirm", data)["object"]
        self.assertIn("cargo", row(self.su, uid)["missing"])
