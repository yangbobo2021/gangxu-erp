# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Check audience decisions from the public portals, including ordinary inline forwards."""

from email import message_from_bytes, policy
from io import BytesIO
import json

from django.test import TestCase
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from core.access import principal
from core.contracts import Problem
from core.models import Event
from dev.scenario import act
from modules.mailroom.models import Arrival, Reading
from runtime import inbox, intake, reading
from .test_adopt import Timeline, rows, edit
from .test_channel import message, setup


def pdf(line):
    writer = PdfWriter()
    page = writer.add_blank_page(595, 842)
    font = DictionaryObject(
        {
            NameObject(k): NameObject(v)
            for k, v in {"/Type": "/Font", "/Subtype": "/Type1", "/BaseFont": "/Helvetica"}.items()
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    stream = DecodedStreamObject()
    stream.set_data(f"BT /F1 12 Tf 40 760 Td ({line}) Tj ET".encode("ascii"))
    page[NameObject("/Contents")] = stream
    out = BytesIO()
    writer.write(out)
    return out.getvalue(), dict(maintype="application", subtype="pdf", filename="scan.pdf")


def forward(source, cover, subject, *, attachment=None, quote=None):
    prev = message_from_bytes(source, policy=policy.SMTP)
    lines = quote or prev.get_body(("plain",)).get_content().strip()
    body = cover + "\n" + "\n".join("> " + s for s in lines.splitlines())
    raw = message(subject, body, "handover@a.example", parts=[attachment] if attachment else [])
    current = message_from_bytes(raw, policy=policy.SMTP)
    current["In-Reply-To"] = str(prev["Message-ID"])
    return current.as_bytes()


class Custody(TestCase):
    def setUp(self):
        self.people = setup()
        self.su = self.people["su"]
        self.pack = pdf("Packing details | gross weight 91 kg")
        self.first = message("询价 PN-308", "浦东至法兰克福，请核货好时间。", parts=[self.pack])

    def test_opaque_and_finance_documents_are_screened_before_access_or_analysis(self):
        bills = [
            message("资料一", "两份随附资料，请查收。", parts=[pdf("Statement of Account 8316.15")]),
            message("资料二", "两份随附资料，请查收。", parts=[pdf("ACCOUNT  STATEMENT  8316.15")]),
            message("资料三", "两份随附资料，请查收。", parts=[pdf("Credit Note - 8316.15")]),
            message("资料四", "两份随附资料，请查收。", parts=[pdf("Confidential summary 8316.15")]),
            message("资料五", "款项请财务同事处理。", parts=[self.pack]),
            message("资料六", "请核对附件", parts=[(b"%PDF-1.7\ntruncated", self.pack[1])]),
            message(
                "资料七",
                "转给负责核算的同事。",
                parts=[pdf("Packing details, gross 91 kg, EUR 8316.15")],
            ),
        ]
        intake.collect("SHA-A", Timeline(*bills))
        self.assertEqual(Reading.objects.filter(state="isolated").count(), len(bills))
        self.assertIsNone(reading.claim("SHA-A"))
        finance = rows(self.people["xu"])
        self.assertEqual(len(finance), len(bills))
        self.assertIn("8316.15", json.dumps(finance))
        for m in [self.su, self.people["lin"], self.people["chen"]]:
            self.assertNotIn("8316.15", json.dumps(rows(m)))
            with principal(m.user) as actor:
                for bill in finance:
                    self.assertEqual(bill["owner"], "许晴")
                    for n in (0, 1):
                        with self.assertRaises(Problem):
                            inbox.original(actor, bill["materials"][0]["document"], n)

    def test_text_quoted_forward_two_arrivals_no_new_responsibility_or_model_charge(self):
        wrappers = [
            forward(self.first, cover, subject, attachment=self.pack)
            for cover, subject in [
                ("原信转呈，未增补要求。", "Fw: 询价 PN-308"),
                ("转交查阅。", "Fwd: 询价 PN-308"),
            ]
        ]
        intake.collect("SHA-A", Timeline(self.first, *wrappers))
        self.assertEqual(Reading.objects.count(), 1)
        (row,) = rows(self.su)
        self.assertEqual(len(row["materials"]), 1)
        self.assertEqual(len(row["materials"][0]["arrivals"]), 3)
        self.assertEqual(Arrival.objects.values("canonical").distinct().count(), 1)
        self.assertEqual(Arrival.objects.values("document").distinct().count(), 3)

    def test_incomplete_quotation_requires_explicit_copy_review_and_keeps_both_sources(self):
        plausible = forward(
            self.first, "请复核一下。", "Fw: PN-308", quote="浦东至法兰克福", attachment=self.pack
        )
        intake.collect("SHA-A", Timeline(self.first, plausible))
        (row,) = rows(self.su)
        self.assertEqual(len(row["materials"]), 2)
        first, possible = row["materials"]
        self.assertEqual(possible["status"], "possible_copy")
        self.assertEqual(possible["reading"]["state"], "manual")
        self.assertEqual(row["available"], [first["document"]])
        self.assertNotIn(possible["document"], [x["document"] for x in row["draft"]["options"]])
        data = edit(row, document=possible["document"], duplicate=True)
        with self.assertRaises(Problem):
            act(self.people["lin"], "intake.reconcile", data)
        act(self.su, "intake.reconcile", data)
        (result,) = rows(self.su)
        self.assertEqual(result["materials"][1]["status"], "copy")
        self.assertEqual(len(result["materials"][0]["arrivals"]), 2)
        self.assertEqual(Arrival.objects.values("canonical").distinct().count(), 1)
        self.assertTrue(
            Event.objects.filter(kind="arrival", receipt__action="intake.reconcile").exists()
        )

    def test_new_instructions_and_changed_attachments_are_never_folded_into_old_mail(self):
        different = forward(self.first, "请更正为 155 kg。", "Re: PN-308", attachment=self.pack)
        changed = forward(self.first, "供参阅。", "Fw: PN-308", attachment=pdf("Gross weight 180 kg"))
        intake.collect("SHA-A", Timeline(self.first, different, changed))
        self.assertEqual(Arrival.objects.values("canonical").distinct().count(), 3)
        self.assertEqual(Reading.objects.count(), 3)
        self.assertTrue(all(r["pending_count"] for r in rows(self.su)))

    def test_forward_separator_is_metadata_but_a_postscript_is_not(self):
        same = forward(
            self.first,
            "原信转发。\n----- Forwarded message -----",
            "Fwd: 询价 PN-308",
            attachment=self.pack,
        )
        postscript = message_from_bytes(same, policy=policy.SMTP)
        postscript.replace_header("Message-ID", "<postscript@relay.example>")
        part = postscript.get_body(("plain",))
        part.set_content(part.get_content() + "\n另外还有三箱，请另核。")
        intake.collect("SHA-A", Timeline(self.first, same, postscript.as_bytes()))
        self.assertEqual(
            Arrival.objects.get(uid="2").canonical_id, Arrival.objects.get(uid="1").document_id
        )
        self.assertEqual(
            Arrival.objects.get(uid="3").canonical_id, Arrival.objects.get(uid="3").document_id
        )
        self.assertEqual(Reading.objects.count(), 2)
