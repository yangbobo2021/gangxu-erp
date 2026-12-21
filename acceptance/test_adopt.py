# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Use the public contracts for human decisions. Inspect the stored effects independently."""

from datetime import timedelta
import json

from django.test import TestCase
from pydantic import ValidationError

from core.access import principal
from core.contracts import Problem
from core.models import Event, Job
from dev.scenario import act, clock, intake as r0
from modules.inquiry.models import Inquiry
from modules.mailroom.models import Link
from modules.parties.models import Contact
from runtime import inbox, intake, operations, reading
from .test_channel import Folder, message, setup

FIRST = "浦东 PVG 到法兰克福 FRA 空运。纸质笔记本，15 箱，毛重 120 kg，1.3 方，下周二货好。机场到机场，直达优先。"
CLARIFY = "更正 LC-184，毛重 125 kg，体积 1.3 m³，2026-12-29 09:00 货好。"


def rows(m, topic="intake", **params):
    with principal(m.user) as a:
        return operations.query(a, dict(topic=topic, **params))["rows"]


def perform(m, name, mode, body):
    with principal(m.user) as a:
        return operations.execute(a, name, mode, body)


def edit(row, **kwargs):
    return dict(id=row["id"], version=row["version"], reason="按客户澄清逐项核实", **kwargs)


def choose(field, value, document, mode="manual", source="body"):
    return dict(field=field, document=document, source=source, value=value, mode=mode)


def manual(row, to):
    first, last = row["available"][0], row["available"][-1]
    picks = [
        choose(k, v, first)
        for k, v in dict(
            route="PVG-FRA", service="机场到机场", cargo="纸质笔记本", boxes="15", preference="直达优先"
        ).items()
    ]
    picks += [
        choose(k, v, last)
        for k, v in dict(gross_kg="125", volume_cbm="1.3", ready_at="2026-12-29T09:00:00+08:00").items()
    ]
    return edit(row, documents=row["available"], choices=picks, to=to.id)


class Timeline(Folder):
    def fetch(self, uid):
        when, raw = super().fetch(uid)
        return when + timedelta(minutes=int(uid) - 1), raw


def pair():
    return Timeline(
        message(
            "询价 LC-184",
            FIRST,
            parts=[(b"TOTAL: 125 kg", dict(maintype="text", subtype="plain", filename="weights.txt"))],
        ),
        message("Re: LC-184", CLARIFY),
    )


class Adopt(TestCase):
    def setUp(self):
        self.people = setup()
        self.su = self.people["su"]
        self.lin = self.people["lin"]
        self.folder = pair()

    def test_confirm_only_with_resolution_manual_review_and_explicit_handoff(self):
        intake.configure("SHA-A", enabled=True, model=False)
        intake.collect("SHA-A", Timeline(self.folder.items[0]))
        row = rows(self.su)[0]
        self.assertTrue(row["draft"]["differences"]["gross_kg"]["unresolved"])
        self.assertEqual(row["recommend"]["name"], "林悦")
        self.assertEqual(row["owner"], "苏禾")
        self.assertEqual(row["materials"][0]["reading"]["state"], "off")
        with self.assertRaises(Problem):
            act(self.su, "inquiry.register", r0())
        with self.assertRaises(Problem):
            act(self.su, "intake.confirm", manual(row, self.lin))
        original = row["available"][0]
        rejection = choose("gross_kg", "120", original, "reject")
        fix = choose("cargo", "纸质笔记本（纸品）", original)
        act(self.su, "intake.decide", edit(row, choices=[rejection, fix]))
        changed = rows(self.su)[0]
        self.assertEqual(changed["decisions"]["rejected"][0]["value"], "120")
        with self.assertRaises(Problem):
            act(self.su, "intake.decide", edit(changed, choices=[choose("gross_kg", "120.0", original)]))
        intake.collect("SHA-A", self.folder)
        row = rows(self.su)[0]
        self.assertFalse(row["draft"]["differences"]["gross_kg"]["unresolved"])
        payload = manual(row, self.lin)
        payload["choices"] = [item for item in payload["choices"] if item["field"] != "cargo"]
        with self.assertRaises(Problem):
            # A stored choice is useful on resume, but cannot override an unchecked field.
            perform(self.su, "intake.confirm", "preview", {"data": payload})
        payload["choices"].append(fix)
        preview = perform(self.su, "intake.confirm", "preview", {"data": payload})
        self.assertFalse(Inquiry.objects.filter(team_id="SHA-A").exists())
        body = {"ticket": preview["ticket"], "data": payload, "key": "first-act"}
        first = perform(self.su, "intake.confirm", "commit", body)
        self.assertEqual(first, perform(self.su, "intake.confirm", "commit", body))
        with self.assertRaises(Problem):
            perform(
                self.su, "intake.confirm", "commit", body | {"data": payload | {"reason": "另一理由"}}
            )
        with self.assertRaises(Problem):
            perform(self.su, "intake.confirm", "commit", body | {"key": "other"})
        q = Inquiry.objects.get(team_id="SHA-A")
        self.assertEqual(q.gross_kg, 125)
        self.assertEqual(q.cargo, "纸质笔记本（纸品）")
        self.assertEqual((q.owner, q.pending), (self.su, self.lin))
        self.assertEqual(q.due_at, clock("11:00"))
        self.assertEqual(Link.objects.filter(inquiry=q.pk, active=True).count(), 2)
        self.assertEqual(Event.objects.filter(receipt_id=first["receipt"]).count(), 4)
        rec = rows(self.lin)[0]
        self.assertEqual(rec["owner_id"], self.su.id)
        act(self.lin, "inquiry.decline", edit(rec["current"]))
        q.refresh_from_db()
        self.assertEqual((q.owner_id, q.pending_id), (self.su.id, None))
        act(self.su, "inquiry.assign", edit(rows(self.su)[0]["current"], to=self.lin.id))
        act(self.lin, "inquiry.accept", edit(rows(self.lin)[0]["current"]))
        self.assertEqual(rows(self.lin)[0]["owner_id"], self.lin.id)
        self.assertEqual(Job.objects.get().due_at, clock("11:00"))

    def test_preview_requires_current_grant_contact_and_scope(self):
        intake.collect("SHA-A", self.folder)
        row = rows(self.su)[0]
        data = manual(row, self.lin)
        ticket = perform(self.su, "intake.confirm", "preview", {"data": data})["ticket"]
        payload = dict(ticket=ticket, key="no", data=data)
        intake.configure("SHA-A", enabled=False, model=False)
        with self.assertRaises(Problem):
            perform(self.su, "intake.confirm", "commit", payload)
        Contact.objects.filter(account__team_id="SHA-A").update(roles=["inquire"])
        with self.assertRaises(Problem):
            act(self.su, "intake.confirm", data)
        self.assertFalse(Inquiry.objects.filter(team_id="SHA-A").exists())
        self.assertEqual(Link.objects.count(), 0)

    def test_late_model_is_not_a_human_and_cannot_undo_a_choice(self):
        from .test_reading import Reader

        intake.collect("SHA-A", self.folder)
        su = self.su

        class Late(Reader):
            def propose(self, *args):
                row = rows(su)[0]
                act(
                    su,
                    "intake.decide",
                    edit(row, choices=[choose("cargo", "笔记本（客户已核）", row["available"][0])]),
                )
                return super().propose(*args)

        reading.step("SHA-A", Late())
        row = rows(su)[0]
        self.assertEqual(row["materials"][0]["reading"]["state"], "stale")
        self.assertEqual(row["draft"]["suggestions"]["cargo"]["value"], "笔记本（客户已核）")

    def test_restricted_mail_is_absent_from_queries_events_original_and_export(self):
        mixed = message("签收及对账单", "LC-184 截单请确认。签收未匹配。财务账单 USD 12937")
        intake.collect("SHA-A", Timeline(*self.folder.items, mixed))
        financial = rows(self.people["xu"])[0]
        self.assertIn("12937", json.dumps(financial))
        pk = financial["materials"][0]["document"]
        for viewer in (self.su, self.lin, self.people["chen"]):
            self.assertNotIn("12937", json.dumps(rows(viewer)))
            with principal(viewer.user) as actor:
                with self.assertRaises(Problem):
                    inbox.original(actor, pk, 0)
                with self.assertRaises(Problem):
                    operations.events(actor, {"kind": "demand", "object": financial["id"]})
        with self.assertRaises(Problem):
            rows(self.people["b"], object=financial["id"])

    def test_explicit_target_amendment_and_unlink_with_history(self):
        intake.collect("SHA-A", self.folder)
        act(self.su, "intake.confirm", manual(rows(self.su)[0], self.lin))
        self.folder.items.append(message("更正", "LC-184 毛重 125 kg，刚才发错了，改成 245 kg。"))
        intake.collect("SHA-A", self.folder)
        row = rows(self.su)[0]
        self.assertTrue(row["current"]["holds"])
        self.assertEqual(row["current"]["gross_kg"], "125.000")
        doc = row["available"][0]

        def change(v):
            return edit(row, documents=[doc], choices=[choose("gross_kg", v, doc)])

        with self.assertRaises(Problem):
            act(self.su, "intake.confirm", change("125"))
        act(self.su, "intake.confirm", change("245"))
        q = Inquiry.objects.get(team_id="SHA-A")
        self.assertEqual(q.gross_kg, 245)
        latest = Link.objects.get(document_id=doc)
        act(self.su, "mail.unlink", dict(id=str(latest.pk), version=1, reason="错挂"))
        self.assertEqual(rows(self.su)[0]["materials"][-1]["status"], "detached")
        self.assertEqual(Event.objects.filter(kind="link", object=str(latest.pk)).count(), 2)

    def test_unknowns_and_unauthorised_sender_cannot_be_promoted(self):
        base = self.folder.items[1]
        for text in ("展品回运保证设备一致", "不换机", "周五送到仓", "两个40高柜"):
            with self.subTest(text=text):
                raw = message("LC-184", FIRST + text)
                self.folder.items.append(raw)
        self.folder.items.append(message("LC-184", CLARIFY, sender="other@a.example"))
        intake.collect("SHA-A", self.folder)
        self.assertEqual(len(rows(self.su)), 2)
        for row in rows(self.su):
            self.assertTrue(row["issues"])
            with self.assertRaises((Problem, ValidationError)):
                act(self.su, "intake.confirm", manual(row, self.lin))
        self.assertNotEqual(base, self.folder.items[-1])
