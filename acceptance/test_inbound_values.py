# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Corrections and spreadsheet numbers must be scoped before suggestions or acceptance."""

from io import BytesIO

from django.test import TestCase
from openpyxl import Workbook

from core.agent import Answer
from core.contracts import Problem
from dev.scenario import act
from modules.inquiry.models import Inquiry
from runtime import intake, reading
from .test_channel import message, setup
from .test_adopt import pair, choose, edit, manual, rows


def cargo_sheet():
    buf = BytesIO()
    workbook = Workbook()
    old = workbook.active
    old.title = "历史留存"
    old.append(["参考号", "总箱数"])
    old.append(["LC-184", 32])
    current = workbook.create_sheet("出货明细")
    current.append(["客户参考", "箱数", "备注"])
    current.append(["LC-531", 87, "旁观"])
    current.append(["LC-184", 17, "整批"])
    workbook.save(buf)
    workbook.close()
    return buf.getvalue(), dict(
        maintype="application",
        subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename="明细.xlsx",
    )


class Corrections(TestCase):
    def setUp(self):
        people = setup()
        self.su = people["su"]
        self.folder = pair()
        intake.configure("SHA-A", enabled=True, model=False)
        intake.collect("SHA-A", self.folder)
        act(self.su, "intake.confirm", manual(rows(self.su)[0], people["lin"]))
        intake.configure("SHA-A", enabled=True, model=True)

    def amend(self, text, parts=()):
        self.folder.items.append(message("LC-184", text, parts=parts))
        intake.collect("SHA-A", self.folder)
        return rows(self.su)[0]

    def confirm(self, row, field, v, src="body"):
        doc = row["available"][-1]
        return act(
            self.su,
            "intake.confirm",
            edit(row, documents=[doc], choices=[choose(field, v, doc, source=src)]),
        )

    def test_explicit_retraction_old_quantity_never_returns(self):
        row = self.amend("LC-184 毛重 125 kg 写错了，应该是 230 kg。\n> LC-601 72 kg")
        with self.assertRaises(Problem):
            self.confirm(row, "gross_kg", "125")
        self.confirm(row, "gross_kg", "230")
        self.assertEqual(Inquiry.objects.get(team_id="SHA-A").gross_kg, 230)

    def test_an_estimate_or_a_question_does_not_resolve_conflict(self):
        row = self.amend("LC-184 毛重 125 kg，可能有错，应该是 230 kg 吗？")
        with self.assertRaises(Problem):
            self.confirm(row, "gross_kg", "230")

    def test_cell_requires_a_current_sheet_a_matching_row_and_its_own_units(self):
        row = self.amend("LC-184 件数看出货明细。", [cargo_sheet()])
        cells = {v["text"]: v["key"] for v in row["materials"][-1]["locations"] if v["text"].isdigit()}
        self.assertEqual(set(cells), {"32", "17", "87"})

        class Reader:
            def propose(self, skill, context):
                return Answer(
                    dict(
                        items=[
                            dict(field="boxes", value=n, quote=n, source=key) for n, key in cells.items()
                        ]
                    ),
                    {"tokens": 51},
                )

        self.assertTrue(reading.step("SHA-A", Reader()))
        row = rows(self.su)[0]
        self.assertEqual(
            [i["value"] for i in row["materials"][-1]["reading"]["result"]["items"]], ["17"]
        )
        self.assertEqual(row["draft"]["suggestions"]["boxes"]["source"], cells["17"])
        for n in ("32", "87"):
            with self.assertRaises(Problem):
                self.confirm(row, "boxes", n, cells[n])
        self.confirm(row, "boxes", "17", cells["17"])
        self.assertEqual(Inquiry.objects.get(team_id="SHA-A").boxes, 17)

    def test_new_customer_ref_overrides_an_inherited_subject_without_touching_existing_work(self):
        before = rows(self.su)[0]
        self.folder.items.append(
            message(
                "Re: LC-184", "借用原主题。LC-993 是另一批，唛头 CX-122，设备号 DZ-923。请单独报空运价。"
            )
        )
        intake.collect("SHA-A", self.folder)
        by_ref = {r["reference"]: r for r in rows(self.su)}
        self.assertEqual(set(by_ref), {"LC-184", "LC-993"})
        self.assertEqual(by_ref["LC-184"], before)
        self.assertFalse(by_ref["LC-993"]["inquiry"])
        self.assertEqual(by_ref["LC-993"]["owner"], "苏禾")

    def test_mark_and_equipment_ids_are_not_request_references(self):
        row = self.amend("唛头更正为 CX-122，设备号为 DZ-923。")
        self.assertEqual(len(rows(self.su)), 1)
        self.assertEqual(row["reference"], "LC-184")
        self.assertEqual(len(row["available"]), 1)

    def test_unattributed_reuse_cannot_become_a_formal_correction_to_the_subject(self):
        before = rows(self.su)[0]
        self.folder.items.append(message("Re: LC-184", "请核查另一票。货好时间是否确认？"))
        intake.collect("SHA-A", self.folder)
        result = rows(self.su)
        self.assertEqual(len(result), 2)
        self.assertEqual(next(r for r in result if r["reference"] == "LC-184"), before)
        unclear = next(r for r in result if not r["reference"])
        self.assertTrue(unclear["issues"])
        self.assertNotEqual(unclear["owner"], "")

    def test_previously_unhandled_older_amendment_may_not_replace_a_newer_adopted_one(self):
        self.amend("LC-184 毛重改为 171 kg。")
        row = self.amend("LC-184 毛重改为 188 kg。")
        self.confirm(row, "gross_kg", "188")
        old = rows(self.su)[0]
        with self.assertRaises(Problem):
            self.confirm(old, "gross_kg", "171")
        self.assertEqual(Inquiry.objects.get(team_id="SHA-A").gross_kg, 188)
