# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Keep requests made by the previous pricing form recognizable after an upgrade."""

from hashlib import sha256
import json

from django.test import TestCase, override_settings

from acceptance import test_quote_review
from acceptance.test_adopt import perform
from core.contracts import Problem
from core.models import Receipt
from dev.returned import edit
from dev.scenario import clock
from modules.pricing.models import Draft


@override_settings(GX_MR_RATES=True)
class DraftRetry(test_quote_review.ReviewFixture, TestCase):
    def test_previous_body_keeps_receipt_but_a_different_edit_cannot_reuse_its_key(self):
        self.prepare()
        data = edit(
            self.q,
            "核对回执",
            link=self.order["link"],
            sale="902.85",
            valid_before=clock("12:48", 27).isoformat(),
        )
        ticket = perform(self.lin, "draft.save", "preview", {"data": data})["ticket"]
        body = dict(key="original-save", data=data, ticket=ticket)
        result = perform(self.lin, "draft.save", "commit", body)
        # Frozen wire shape from the preceding version. Do not derive it from today's schema.
        prior = json.dumps(data | {"edit_revision": None}, sort_keys=True, separators=(",", ":"))
        record = Receipt.objects.get(pk=result["receipt"])
        self.assertEqual(record.digest, sha256(prior.encode()).hexdigest())
        count = Draft.objects.count(), Receipt.objects.count()
        self.assertEqual(perform(self.lin, "draft.save", "commit", body), result)
        for change in ({"sale": "902.86"}, {"opened": {"revision": 0, "basis": "a" * 64}}):
            with self.assertRaises(Problem):
                perform(self.lin, "draft.save", "commit", body | {"data": data | change})
        self.assertEqual((Draft.objects.count(), Receipt.objects.count()), count)
