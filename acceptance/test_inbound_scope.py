# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Exercise cross-source physical contradictions and explicitly untouched sibling requests."""

from django.test import TestCase

from core.contracts import Problem
from dev.scenario import act
from modules.inquiry.models import Inquiry
from runtime import intake
from .test_adopt import FIRST, CLARIFY, Timeline, choose, edit, manual, pair, rows
from .test_channel import Folder, message, setup
from .test_custody import pdf


class QuantityScope(TestCase):
    def setUp(self):
        self.people = setup()
        self.user = self.people["su"]
        intake.configure("SHA-A", enabled=True, model=False)

    def first(self, attachment, body=None):
        body = body or FIRST.replace("120 kg", "125 kg").replace("下周二", "2026-12-29 09:00 ")
        self.folder = Timeline(message("询价 LC-184", body, parts=[pdf(attachment)]))
        intake.collect("SHA-A", self.folder)
        return rows(self.user)[0]

    def test_net_over_gross_blocks_until_explained(self):
        row = self.first("PACKING LIST  NET WEIGHT ONLY: 152 kg")
        self.assertIn("净重", " ".join(row["issues"]))
        self.assertNotIn("gross_kg", row["draft"]["suggestions"])
        with self.assertRaises(Problem):
            act(self.user, "intake.confirm", manual(row, self.people["lin"]))
        self.assertFalse(Inquiry.objects.filter(team_id="SHA-A").exists())
        self.folder.items.append(message("Re: LC-184", "LC-184 复核净重 115 kg。" + CLARIFY))
        intake.collect("SHA-A", self.folder)
        fixed = rows(self.user)[0]
        self.assertFalse(fixed["issues"])
        act(self.user, "intake.confirm", manual(fixed, self.people["lin"]))
        self.assertEqual(Inquiry.objects.get(team_id="SHA-A").gross_kg, 125)

    def test_billable_weight_does_not_create_a_physical_contradiction(self):
        row = self.first("PACKING LIST  NET WEIGHT 100 kg   CHARGEABLE WEIGHT 158 kg")
        self.assertFalse(row["issues"])
        act(self.user, "intake.confirm", manual(row, self.people["lin"]))
        self.assertEqual(Inquiry.objects.get(team_id="SHA-A").gross_kg, 125)

    def test_same_second_is_not_revision_order(self):
        f = Folder(*pair().items)
        intake.collect("SHA-A", f)
        d = rows(self.user)[0]
        self.assertTrue(d["draft"]["differences"]["gross_kg"]["unresolved"])
        with self.assertRaises(Problem):
            act(self.user, "intake.confirm", manual(d, self.people["lin"]))
        self.assertFalse(Inquiry.objects.filter(team_id="SHA-A").exists())


class Addressing(TestCase):
    def setUp(self):
        people = setup()
        self.user = people["su"]
        self.folder = pair()
        self.folder.items.extend(
            [
                message("TS-920", FIRST),
                message("Re: TS-920", CLARIFY.replace("LC-184", "TS-920")),
            ]
        )
        intake.collect("SHA-A", self.folder)
        for row in rows(self.user):
            act(self.user, "intake.confirm", manual(row, people["lin"]))

    def by_ref(self):
        return {r["reference"]: r for r in rows(self.user)}

    def test_unchanged_sibling_keeps_its_version_and_prior_evidence(self):
        before = self.by_ref()["TS-920"]
        self.folder.items.append(
            message(
                "Re: TS-920",
                "TS-920 正常，不改日期。仅调整 LC-184，货好改为 2026-12-30 17:00。\n> TS-920 原来 120 kg",
                parts=[pdf("PACKING LIST | TS-920 | 277 kg")],
            )
        )
        intake.collect("SHA-A", self.folder)
        result = self.by_ref()
        self.assertEqual(result["TS-920"], before)
        row = result["LC-184"]
        self.assertEqual(set(row["draft"]["suggestions"]), {"ready_at"})
        (doc,) = row["available"]
        choice = choose("ready_at", "2026-12-30T17:00:00+08:00", doc)
        act(self.user, "intake.confirm", edit(row, documents=[doc], choices=[choice]))
        self.assertEqual(self.by_ref()["TS-920"], before)

    def test_unchanged_field_does_not_hide_a_change_on_the_same_request(self):
        self.folder.items.append(
            message("两票", "TS-920 日期不变，毛重改为 151 kg。LC-184 毛重改为 155 kg。")
        )
        intake.collect("SHA-A", self.folder)
        for ref, value in [("TS-920", "151"), ("LC-184", "155")]:
            row = self.by_ref()[ref]
            self.assertEqual(row["draft"]["suggestions"]["gross_kg"]["value"], value)
            self.assertTrue(row["current"]["holds"])

    def test_uncertain_target_cannot_borrow_a_thread_reference(self):
        before = self.by_ref()
        self.folder.items.append(
            message("Re: TS-920", "上回两批中有一票要改到 190 kg，单号还在找，稍后补上。")
        )
        intake.collect("SHA-A", self.folder)
        after = self.by_ref()
        for key in before:
            self.assertEqual(after[key], before[key])
        self.assertTrue(after[""]["owner"] and after[""]["issues"])

    def test_negated_alternative_cannot_override_the_requested_weight(self):
        self.folder.items.append(message("Re: TS-920", "TS-920 的毛重请按 114 kg。不是 141 kg。"))
        intake.collect("SHA-A", self.folder)
        row = self.by_ref()["TS-920"]
        (doc,) = row["available"]

        def apply(value):
            act(
                self.user,
                "intake.confirm",
                edit(row, documents=[doc], choices=[choose("gross_kg", value, doc)]),
            )

        with self.assertRaises(Problem):
            apply("141")
        apply("114")
        self.assertEqual(Inquiry.objects.get(team_id="SHA-A", reference="TS-920").gross_kg, 114)

    def test_resending_an_old_attachment_for_the_file_is_not_a_second_change(self):
        part = pdf("Packing list | GROSS WEIGHT: 130 kg")
        self.folder.items.append(message("TS-920", "TS-920 更正见附表。", parts=[part]))
        intake.collect("SHA-A", self.folder)
        row = self.by_ref()["TS-920"]
        (doc,) = row["available"]
        act(
            self.user,
            "intake.confirm",
            edit(row, documents=[doc], choices=[choose("gross_kg", "130", doc, source="p1.1")]),
        )
        self.folder.items.append(message("TS-920", "TS-920 毛重调整到 135 kg。"))
        intake.collect("SHA-A", self.folder)
        row = self.by_ref()["TS-920"]
        (doc,) = row["available"]
        act(
            self.user,
            "intake.confirm",
            edit(row, documents=[doc], choices=[choose("gross_kg", "135", doc)]),
        )
        before = self.by_ref()["TS-920"]
        self.folder.items.append(
            message("仅留档 TS-920", "上次的旧附件补发，别改已确认的毛重。", parts=[part])
        )
        intake.collect("SHA-A", self.folder)
        saved = self.by_ref()["TS-920"]
        self.assertEqual(saved["current"], before["current"])
        self.assertNotIn("gross_kg", saved["draft"]["suggestions"])
        historic = saved["materials"][-1]["document"]
        with self.assertRaises(Problem):
            act(
                self.user,
                "intake.confirm",
                edit(
                    saved,
                    documents=[historic],
                    choices=[choose("gross_kg", "130", historic, source="p1.1")],
                ),
            )
