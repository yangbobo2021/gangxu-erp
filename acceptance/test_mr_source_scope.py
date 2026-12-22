# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Historical attachments remain visible, while only fresh facts enter the intake model."""

import json

from django.test import TestCase

from runtime import intake, reading
from .doubles import Reply
from .test_adopt import Timeline, rows
from .test_channel import message, setup


class HistoricalInput(TestCase):
    def test_same_name_same_and_distinct_contents_in_one_letter(self):
        people = setup()

        def part(kg):
            return (
                f"Gross weight: {kg} kg".encode(),
                dict(maintype="text", subtype="plain", filename="packing.txt"),
            )

        folder = Timeline(message("QT-904 空运询价", "机场到机场，毛重待核。", parts=[part(312)]))
        intake.collect("SHA-A", folder)
        engine = Reply({"items": []})
        self.assertTrue(reading.step("SHA-A", engine))
        self.assertIn("312 kg", engine.last)
        folder.items.append(
            message("Re: QT-904", "QT-904 本次按新重量，旧表只留档。", parts=[part(312), part(336)])
        )
        intake.collect("SHA-A", folder)
        self.assertTrue(reading.step("SHA-A", engine))
        doc = rows(people["su"])[0]["materials"][-1]
        self.assertEqual(doc["historical_parts"], [1])
        self.assertEqual(len(doc["parts"]), 2)
        self.assertIn("312 kg", str(doc["locations"]))
        self.assertNotIn("312 kg", engine.last)
        self.assertIn("336 kg", json.loads(engine.last)["sources"]["p2.1"])
        self.assertEqual(engine.calls, 2)
