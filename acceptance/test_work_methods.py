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

    def test_same_letter_prevents_both_a_fresh_send_and_reuse_of_a_signed_preview(self):
        from dev.returned import letter

        data = self.save("845.00") | dict(to=self.zhou.pk, due_at=clock("12:48", 24))
        with principal(self.lin.user) as a:
            ready = operations.execute(a, "draft.submit", "preview", dict(data=data))
        at = clock("12:11", 24, advance=True)
        correction = letter("更正 LC-184", "LC-184 实际毛重为 258 kg，其他票不改。", at)
        act(self.p["su"], "intake.import", dict(message=correction, received_at=at, reason="客户更正"))
        before = (Receipt.objects.count(), Event.objects.count())
        with principal(self.lin.user) as a:
            with self.assertRaises(Problem):
                operations.execute(a, "draft.submit", "preview", dict(data=data))
            with self.assertRaises(Problem):
                operations.execute(
                    a, "draft.submit", "commit", dict(data=data, key="old-send", ticket=ready["ticket"])
                )
        self.assertEqual(before, (Receipt.objects.count(), Event.objects.count()))
        self.assertFalse(models.DraftReview.objects.exists())
        self.assertFalse(models.Selection.objects.exists())
        self.assertEqual(row(self.lin, self.uid)["gross_kg"], self.quote["gross_kg"])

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

    def test_reuse_on_next_inquiry_then_allow_one_local_exception(self):
        from dev.returned import letter
        from dev.journey import review

        src = models.RateHelp.objects.filter(inquiry=self.uid, job__state="done").first()
        act(
            self.lin,
            "buy.method",
            dict(
                id=str(src.pk),
                version=src.job.version,
                revision=0,
                choice="keep",
                reason="普通空运出口优先请原采购",
            ),
        )
        duty = self.p["su"]
        stamp = clock("12:10", 24)
        body = "LC-186，PVG 到 FRA，机场到机场。纸质笔记本，15 箱，毛重 125 kg，体积 1.3 m³，2026-12-29 09:00 货好。直达优先。"
        act(
            duty,
            "intake.import",
            dict(message=letter("询价 LC-186", body, stamp), received_at=stamp, reason="新一票"),
        )
        item = next(d for d in read(duty, "intake") if d["reference"] == "LC-186")
        doc = item["available"][0]
        fields = dict(
            route="PVG-FRA",
            service="机场到机场",
            cargo="纸质笔记本",
            boxes="15",
            preference="直达优先",
            gross_kg="125",
            volume_cbm="1.3",
            ready_at=clock("09:00", 29).isoformat(),
        )
        choices = [
            dict(field=k, value=v, source="body", mode="manual", document=doc) for k, v in fields.items()
        ]
        task = act(
            duty,
            "intake.confirm",
            edit(
                item,
                "仅新一票",
                documents=[doc],
                to=self.lin.pk,
                choices=choices,
                for_pricing=[k for k in fields if k != "preference"],
            ),
        )
        uid = task["object"]
        act(self.lin, "inquiry.accept", edit(row(self.lin, uid), "已接新票"))
        link = read(self.lin, "mail", object=uid)[0]["id"]
        act(self.lin, "party.confirm", dict(inquiry=uid, link=link, reason="确认新票客户与付款人"))
        review(self.lin, uid, link, ["preference"])
        with principal(self.lin.user) as a:
            method = workspace.page(a, dict(inquiry=uid))["method"]
        self.assertEqual(method["suggested"], self.zhou.pk)
        order = act(
            self.lin,
            "buy.request",
            edit(row(self.lin, uid), "仅本票例外", to=self.chen.pk, due_at=clock("12:48", 24)),
        )
        self.assertEqual(Job.objects.get(pk=order["object"]).pending_id, self.chen.pk)
        self.assertEqual(models.Method.objects.get().person_id, self.zhou.pk)
        self.assertEqual(row(self.lin, self.uid), self.quote)
        self.assertFalse(models.RateHelp.objects.filter(inquiry=uid, job__pending=self.zhou).exists())

    def test_completed_review_does_not_hide_the_unanswered_customer(self):
        from runtime import notices

        def current(who):
            with principal(who.user) as a:
                return [t for t in notices.list_work(a, {})["items"] if t["key"] == self.uid]

        fit = self.save("806.00")
        job = self.submit(self.zhou, fit)["object"]
        self.assertEqual([t["state"] for t in current(self.lin)], ["waiting"])
        act(self.zhou, "draft.respond", dict(id=job, version=1, decision="accept", reason="核对成本"))
        act(self.zhou, "buy.select", fit | dict(review=job, review_version=2))
        self.assertEqual([t["state"] for t in current(self.zhou)], ["done"])
        before = Receipt.objects.count(), Event.objects.count()
        for late in (False, True):
            if late:
                clock("15:00", 24, advance=True)
            (entry,) = current(self.lin)
            self.assertEqual((entry["state"], entry["owner"], entry["late"]), ("todo", "林悦", late))
            self.assertIn("首次实质回复", entry["title"])
            self.assertIn("已内部选用", entry["title"])
            self.assertEqual(entry["due"], self.quote["due_at"])
            self.assertEqual(entry["path"], "/decisions/" + self.uid)
            self.assertEqual([t["state"] for t in current(self.zhou)], ["done"])
        self.assertEqual(before, (Receipt.objects.count(), Event.objects.count()))
        self.assertFalse(Receipt.objects.filter(action="inquiry.reply").exists())
