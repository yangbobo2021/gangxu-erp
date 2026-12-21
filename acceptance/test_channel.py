# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Acceptance from the receiving boundary. The sender issues an independent manifest."""

from email.message import EmailMessage
from email.policy import SMTP
from hashlib import sha256

from django.test import TestCase

from core.contracts import Problem
from core.models import Job, Receipt
from dev.scenario import act, clock, seed
from modules.inquiry.models import Demand, Inquiry
from modules.mailroom.models import Arrival, Document, Reading
from runtime import intake


def message(subject, text="空运询价", sender="he.cheng@lc-paper.example", parts=()):
    msg = EmailMessage(policy=SMTP)
    msg["From"] = sender
    msg["To"] = "inbound@air.example"
    msg["Subject"] = subject
    msg["Message-ID"] = "<" + sha256((text + subject).encode()).hexdigest() + "@example>"
    msg["Date"] = clock("08:59")
    msg.set_content(text)
    for item in parts:
        msg.add_attachment(*item[:1], **item[1])
    return msg.as_bytes()


def setup():
    people = seed()
    intake.configure("SHA-A", enabled=True, model=True)
    return people


class Folder:
    epoch = "186"
    fail = set()

    def __init__(self, *items):
        self.items = list(items)
        self.pulls = []

    def inventory(self):
        return self.epoch, [str(i + 1) for i in range(len(self.items))]

    def fetch(self, uid):
        self.pulls.append(uid)
        if uid in self.fail:
            raise OSError
        return clock("09:00"), self.items[int(uid) - 1]


class Channel(TestCase):
    def setUp(self):
        self.people = setup()
        self.a = message("运价 YS-878", "浦东出，15 箱。")
        self.b = message("运价 YS-879", "浦东出，14 箱。")

    def test_missing_uid_is_not_a_watermark(self):
        folder = Folder(self.a, self.b)
        folder.fail = {"1"}
        first = intake.collect("SHA-A", folder)
        self.assertEqual((first["received"], first["gaps"]), (1, ["1"]))
        self.assertFalse(first["complete"])
        missing = Arrival.objects.get(uid="1")
        self.assertEqual(missing.owner.name, "苏禾")
        self.assertIsNone(missing.document_id)
        folder.fail.clear()
        self.assertTrue(intake.collect("SHA-A", folder)["complete"])
        intake.collect("SHA-A", folder)
        self.assertEqual(folder.pulls, ["1", "2", "1"])
        self.assertEqual(Arrival.objects.count(), 2)
        self.assertEqual(Document.objects.count(), 2)
        self.assertEqual(Demand.objects.count(), 2)
        self.assertEqual(Reading.objects.count(), 2)
        self.assertFalse(Inquiry.objects.filter(team_id="SHA-A").exists())
        self.assertEqual(Job.objects.filter(owner=self.people["su"], due_at=clock("11:00")).count(), 2)
        self.assertTrue(Receipt.objects.filter(role="receiver", action="intake.receive").exists())

    def test_read_permission_lost_between_network_and_commit(self):
        folder = Folder(self.a)
        original = folder.fetch

        def revoke(uid):
            intake.configure("SHA-A", enabled=False, model=False)
            return original(uid)

        folder.fetch = revoke
        result = intake.collect("SHA-A", folder)
        self.assertFalse(result["complete"])
        self.assertFalse(Document.objects.exists())
        intake.collect("SHA-A", folder)
        self.assertEqual(folder.pulls, ["1"])
        intake.configure("SHA-A", enabled=True, model=False)
        folder.fetch = original
        self.assertTrue(intake.collect("SHA-A", folder)["complete"])
        self.assertEqual(Reading.objects.get().state, "off")

    def test_import_then_imap_counts_sources_once_each(self):
        import base64

        data = dict(
            message=base64.b64encode(self.a).decode(),
            received_at=clock("09:00").isoformat(),
            reason="投递端凭据 SX7",
        )
        with self.assertRaises(Problem):
            act(self.people["b"], "intake.import", data)
        act(self.people["su"], "intake.import", data)
        result = intake.collect("SHA-A", Folder(self.a, self.b))
        self.assertEqual((result["received"], result["manual"], result["total"]), (2, 1, 2))
        self.assertEqual(Arrival.objects.count(), 3)
        self.assertEqual(Job.objects.count(), 2)
        self.assertEqual(Reading.objects.count(), 2)
        self.assertEqual(Demand.objects.filter(reference="YS-878").count(), 1)

    def test_forward_bytes_mixed_sources_and_quoted_thread(self):
        from email.parser import BytesParser

        original = BytesParser(policy=SMTP).parsebytes(self.a)
        wrapper = message(
            "FW: 运价 YS-878", "FYI", "relay@example.com", [(original, {"filename": "original.eml"})]
        )
        restricted = message(
            "近况",
            "YS-878 核安检。YS-879 核截单。另有签收单。",
            parts=[
                (b"invoice: 7313.04", {"maintype": "text", "subtype": "plain", "filename": "bill.txt"})
            ],
        )
        edit = message("Re: YS-879", "YS-879 改周五。\n> YS-878 请报运价。")
        result = intake.collect("SHA-A", Folder(self.a, self.b, wrapper, restricted, edit))
        self.assertEqual(result["received"], 5)
        self.assertEqual(Demand.objects.count(), 4)
        left = Demand.objects.get(reference="YS-878")
        right = Demand.objects.get(reference="YS-879")
        self.assertEqual(len(left.materials), 2)
        self.assertTrue(left.materials[-1]["sealed"])
        self.assertEqual(len(right.materials), 3)
        self.assertNotIn("878", right.materials[-1]["excerpt"])
        self.assertEqual(Job.objects.get(purpose="finance").owner.name, "许晴")
        self.assertEqual(Job.objects.get(purpose="unmatched").owner.name, "苏禾")
        self.assertEqual(Reading.objects.filter(state="queued").count(), 3)
        self.assertEqual(Reading.objects.filter(state="isolated").count(), 1)

    def test_lost_authority_requires_explicit_restart_and_withdrawal_keeps_deadline(self):
        folder = Folder(self.a, self.b)
        folder.fail = {"2"}
        intake.collect("SHA-A", folder)
        su, lead = self.people["su"], self.people["chen"]
        act(lead, "team.suspend", dict(member=su.id, substitute=lead.id, reason="交班"))
        self.assertEqual(Job.objects.get().owner_id, lead.id)
        self.assertEqual(Job.objects.get().due_at, clock("11:00"))
        self.assertEqual(Arrival.objects.get(uid="2").owner_id, lead.id)

        def denied():
            raise PermissionError

        folder.inventory = denied
        self.assertFalse(intake.collect("SHA-A", folder)["enabled"])
        other = Folder(self.a, self.b)
        self.assertFalse(intake.collect("SHA-A", other)["complete"])
        self.assertFalse(other.pulls)
        intake.configure("SHA-A", enabled=True, model=False)
        self.assertTrue(intake.collect("SHA-A", other)["complete"])
        self.assertEqual(Job.objects.filter(owner=lead).count(), 2)
