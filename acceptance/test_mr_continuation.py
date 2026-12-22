# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""A review of a registered shipment must be resumable even across different intake batches."""

from django.test import TestCase

from core.contracts import Problem
from dev.journey import row, review
from dev.scenario import act
from runtime import intake

from . import test_mr_results
from .test_adopt import choose, edit, message, rows
from .transfer import detach


class FromMailbox(TestCase):
    setUp = test_mr_results.DatedAmendment.setUp

    def mail(self, text):
        self.feed.items.append(message("Re: LC-184", "LC-184 " + text))
        intake.collect("SHA-A", self.feed)
        self.m = self.people["lin"]
        return rows(self.m)[0]["available"][-1]

    def link(self, *documents, weight=None):
        item = rows(self.m)[0]
        act(
            self.m,
            "intake.confirm",
            edit(
                item,
                documents=list(documents),
                choices=[choose("gross_kg", "177", weight)] if weight else [],
                for_pricing=["gross_kg"] if weight else [],
            ),
        )

    def resolve(self, label, yes=True):
        (link,) = [item["id"] for item in rows(self.m, "mail", object=self.uid) if label in item["body"]]
        if yes:
            review(self.m, self.uid, link, [], resume_pricing=True)
        else:
            with self.assertRaises(Problem):
                review(self.m, self.uid, link, [], resume_pricing=True)
        return link

    def holds(self):
        return sorted(k for h in row(self.m, self.uid)["holds"] for k in h["fields"])

    def test_ordered_recovery_then_retract(self):
        paused = self.mail("暂停核价。毛重在复称，先别按 177 kg 计算。")
        with self.assertRaises(Problem):
            self.link(paused, weight=paused)
        self.link(paused)
        self.assertEqual(self.holds(), ["gross_kg", "pricing"])
        self.assertEqual(row(self.m, self.uid)["gross_kg"], "125.000")
        w = self.mail("复称结果已确认，毛重 177 kg。")
        self.link(w, weight=w)
        self.assertEqual(self.holds(), ["pricing"])
        self.resolve("复称结果", False)
        self.link(self.mail("请继续按原范围核价。"))
        self.assertEqual(self.holds(), ["pricing"])
        resumed = self.resolve("请继续")
        self.assertFalse(self.holds())
        self.assertEqual(row(self.m, self.uid)["gross_kg"], "177.000")
        detach(self.m, resumed)
        self.assertEqual(self.holds(), ["pricing"])

    def test_older_pause_and_release_linked_together_after_newer_weight(self):
        p = self.mail("毛重还在复称，暂停核价。")
        w = self.mail("毛重确认 177 kg。")
        self.link(w, weight=w)
        r = self.mail("可以继续核价。")
        self.link(p, r)
        self.assertEqual(self.holds(), ["pricing"])
        self.resolve("可以继续")
        self.assertFalse(self.holds())

    def test_link_permission_first_then_stop_and_weight(self):
        p = self.mail("暂停核价，毛重待我确认。")
        r = self.mail("请恢复核价。")
        self.link(r)
        self.resolve("请恢复", False)
        self.link(p)
        self.resolve("请恢复")
        self.assertEqual(self.holds(), ["gross_kg"])
        w = self.mail("称重确认毛重 177 kg。")
        self.link(w, weight=w)
        self.assertFalse(self.holds())

    def test_newer_refusal_never_reopens_pricing(self):
        self.link(self.mail("暂停核价。"))
        self.link(self.mail("目前还不能恢复核价。"))
        self.resolve("还不能", False)
        self.assertIn("pricing", self.holds())

    def test_later_quantity_without_reuse_requires_separate_check(self):
        self.link(self.mail("暂停核价。毛重仍在复称。"))
        w = self.mail("最终明确毛重 177 kg。")
        item = rows(self.m)[0]
        act(self.m, "intake.confirm", edit(item, documents=[w], choices=[choose("gross_kg", "177", w)]))
        self.assertIn("gross_kg", row(self.m, self.uid)["missing"])
        self.assertEqual(self.holds(), ["gross_kg", "pricing"])
        (doc,) = [x for x in rows(self.m, "mail", object=self.uid) if "最终明确" in x["body"]]
        review(self.m, self.uid, doc["id"], ["gross_kg"])
        self.assertEqual(self.holds(), ["pricing"])
