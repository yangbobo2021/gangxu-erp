# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Changing one term or one person must change the actual command outcome."""

from django.test import TestCase, override_settings
from django.contrib.auth.models import Permission
from core.access import principal
from core.contracts import Problem
from core.models import Job, Event, Receipt
from dev.scenario import seed, act, clock
from dev.journey import row
from dev.returned import read, edit, returned
from modules.procurement import models
from runtime import workspace, operations


def grant(person, code):
    p = Permission.objects.get(content_type__app_label="procurement", codename=code)
    person.user.user_permissions.add(p)
    return p


@override_settings(GX_MR_RATES=True)
class Method(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.p = seed()
        cls.lin, cls.zhou, cls.chen = (cls.p[name] for name in ("lin", "zhou", "chen"))
        cls.uid = returned(cls.p)
        cls.quote = row(cls.lin, cls.uid)
        cls.link = next(
            r["link"] for r in read(cls.lin, "compare", object=cls.uid) if r["cost"] == "706.00"
        )

    def save(self, price):
        data = edit(self.quote, "保留现有时效", link=self.link)
        d = act(self.lin, "draft.save", data | dict(sale=price, valid_before=clock("16:00", 27)))
        return data | dict(draft=d["object"], draft_version=d["version"])

    def submit(self, m, price):
        return act(self.lin, "draft.submit", price | dict(to=m.pk, due_at=clock("12:48", 24)))

    def test_exact_margin_and_changed_terms_are_checked_again_at_final_selection(self):
        grant(self.chen, "decide_draft")
        terms = models.OfficeTerms.objects.create(
            team=self.lin.team, threshold="100", supervisor=self.chen
        )
        low = self.save("805.99")
        with self.assertRaises(Problem):
            self.submit(self.zhou, low)
        invitation = self.submit(self.chen, low)
        act(
            self.chen,
            "draft.respond",
            dict(id=invitation["object"], version=1, decision="decline", reason="调整报价再看"),
        )
        fit = self.save("806")
        invitation = self.submit(self.zhou, fit)
        act(
            self.zhou,
            "draft.respond",
            dict(id=invitation["object"], version=1, decision="accept", reason="恰好符合"),
        )
        data = fit | dict(review=invitation["object"], review_version=2)
        with principal(self.zhou.user) as a:
            preview = operations.execute(a, "buy.select", "preview", dict(data=data))
        terms.threshold = "101"
        terms.save()
        with principal(self.zhou.user) as a:
            with self.assertRaises(Problem):
                operations.execute(
                    a, "buy.select", "commit", dict(data=data, key="obsolete", ticket=preview["ticket"])
                )
        self.assertFalse(models.Selection.objects.exists())
        self.assertEqual(Job.objects.get(pk=invitation["object"]).state, "accepted")

    def test_confirm_narrow_stop_and_do_not_copy_confidential_data(self):
        source = models.RateHelp.objects.filter(inquiry=self.uid, job__state="done").first()
        payload = dict(
            id=str(source.pk),
            version=source.job.version,
            revision=0,
            choice="keep",
            reason="仅用于普通空运出口",
        )
        with self.assertRaises(Problem):
            act(self.chen, "buy.method", payload)
        with principal(self.lin.user) as a:
            info = operations.execute(a, "buy.method", "preview", dict(data=payload))["impact"]
        self.assertIn("岚川", info["hit"])
        self.assertIn("不", info["miss"])
        self.assertFalse(Receipt.objects.filter(action="buy.method").exists())
        saved = act(self.lin, "buy.method", payload)
        event = Event.objects.get(receipt_id=saved["receipt"])
        self.assertNotIn("706", str(event.after.get("sale", "")))
        self.assertFalse({"sale", "cost", "raw", "checks", "body", "prior"}.intersection(event.after))
        with principal(self.zhou.user) as a:
            with self.assertRaises(Problem):
                operations.events(a, dict(kind="method", object=saved["object"]))

        def preferred():
            with principal(self.lin.user) as a:
                return workspace.page(a, dict(inquiry=self.uid))["method"]["suggested"]

        self.assertEqual(preferred(), self.zhou.pk)
        self.zhou.enabled = False
        self.zhou.save()
        self.assertIsNone(preferred())
        self.zhou.enabled = True
        self.zhou.save()
        with self.assertRaises(Problem):
            act(self.lin, "buy.method", payload)
        act(self.lin, "buy.method", payload | dict(revision=1, maximum="200"))
        self.assertIsNone(preferred())
        act(self.lin, "buy.method", payload | dict(revision=2, choice="stop"))
        self.assertIsNone(preferred())
        self.assertEqual(Event.objects.filter(kind="method").count(), 3)
