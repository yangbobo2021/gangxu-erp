# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Read original drafts from the retained receipt. A matching display name is not authority."""

from django.test import TestCase, override_settings
from acceptance.test_quote_review import ReviewFixture
from core.contracts import Problem
from core.models import Event
from dev.journey import row
from dev.returned import edit, read
from dev.scenario import act
from modules.pricing.models import Draft


@override_settings(GX_MR_RATES=True)
class LegacyOwner(TestCase):
    @classmethod
    def setUpTestData(cls):
        c = cls.case = ReviewFixture()
        c.prepare()
        for d in Draft.objects.filter(inquiry=c.uid):
            del d.snapshot["owner_id"]
            d.save(update_fields=["snapshot"])

    def test_resume_old_draft_without_rewriting_it(self):
        c = self.case
        old = list(Draft.objects.order_by("id").values())
        self.assertTrue(c.invite()["object"])
        self.assertEqual(list(Draft.objects.order_by("id").values()), old)

    def test_same_name_of_new_owner_does_not_revive_an_old_draft(self):
        c = self.case
        next_owner = c.p["chen"]
        next_owner.name = c.lin.name
        next_owner.save(update_fields=["name"])
        act(c.lin, "inquiry.assign", edit(c.q, "变更主责", to=next_owner.pk))
        act(next_owner, "inquiry.accept", edit(row(next_owner, c.uid), "已接手"))
        self.assertFalse(any(d["current"] for d in read(next_owner, "drafts", object=c.uid)))

    def test_missing_inquiry_revision_disables_submission(self):
        c = self.case
        # Simulate an incomplete restored history without deleting protected dispatches.
        count = Event.objects.filter(kind="inquiry", object=c.uid, version=c.q["version"]).update(
            object="unrelated"
        )
        self.assertEqual(count, 1)
        with self.assertRaises(Problem):
            c.invite()

    def test_missing_receipt_leaves_that_edition_viewable_only(self):
        c = self.case
        count = Event.objects.filter(kind="draft", object=c.order["draft"], version=1).update(
            object="unrelated"
        )
        self.assertEqual(count, 1)
        visible = {(d["code"], d["sequence"]): d["current"] for d in read(c.lin, "drafts", object=c.uid)}
        self.assertEqual(
            visible, {("A-71", 1): False, ("A-71", 2): True, ("B-29", 1): False, ("B-29", 2): False}
        )
        with self.assertRaises(Problem):
            c.invite()
