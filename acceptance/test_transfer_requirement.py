# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""A new synthetic change, independent of the frozen acceptance inbox."""

from email.message import EmailMessage
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from django.test import TestCase, override_settings

from core.access import principal
from core.contracts import Problem
from dev.journey import drafted, make_drafts, review, row
from dev.scenario import act, attach, clock, seed
from runtime.operations import query


class TransferRequirement(TestCase):
    def setUp(self):
        self.people = seed()
        self.lin, self.buyer = self.people["lin"], self.people["zhou"]
        self.uid, self.other = drafted(self.people)
        clock("11:30", advance=True)
        weight = attach(self.lin, self.uid, 10)["object"]
        clock("11:40", advance=True)
        review(self.lin, self.uid, weight, ["gross_kg"], {"gross_kg": "245"})
        make_drafts(self.people, self.uid)
        self.bystander = row(self.lin, self.other)
        self.before = row(self.lin, self.uid)
        self.quote = "整段运输不接受转机"
        self.link = self.message("12:00", self.quote)

    def message(self, time, quote):
        message = EmailMessage()
        message["From"] = "he.cheng@lc-paper.example"
        message["To"] = "quotes@cypress-forwarding.example"
        message["Date"] = clock(time, advance=True)
        message["Message-ID"] = f"<change-{time.replace(':', '')}@training.example>"
        message["Subject"] = "运输条件调整"
        message.set_content(f"LC-184 本批要求调整，{quote}。")
        filename = "change.eml"
        raw = message.as_bytes()
        with TemporaryDirectory() as directory:
            source = Path(directory)
            (source / filename).write_bytes(raw)
            with override_settings(
                GX_SOURCE_DIR=source, GX_MAIL_BATCH={filename: sha256(raw).hexdigest()}
            ):
                return act(
                    self.lin,
                    "mail.link",
                    {"inquiry": self.uid, "filename": filename, "reason": "关联本票客户补充说明"},
                )["object"]

    def confirm(self, link, quote, policy):
        review(
            self.lin,
            self.uid,
            link,
            ["preference"],
            {"preference": quote},
            transfer_policy=policy,
            resolution="主责逐字核实本次运输要求",
        )

    def rows(self, topic):
        with principal(self.buyer.user) as buyer:
            return query(buyer, {"topic": topic, "object": self.uid})["rows"]

    def test_hold_requires_a_new_decision(self):
        pending = row(self.lin, self.uid)
        self.assertIn("preference", pending["missing"])
        self.assertFalse(any(r["current"] for r in self.rows("drafts")))
        with self.assertRaises(Problem):
            review(self.lin, self.uid, self.link, ["preference"])
        self.assertEqual(row(self.lin, self.uid), pending)
        self.confirm(self.link, self.quote, "no_transfer")
        changed = row(self.lin, self.uid)
        self.assertEqual(changed["transfer_policy"], "no_transfer")
        self.assertEqual(changed["checks"]["preference"]["link"], self.link)
        self.assertEqual(changed["preference"], self.quote)
        self.assertGreater(changed["basis"], self.before["basis"])
        relaxed = "恢复直达优先，转机也可以"
        latest = self.message("12:18", relaxed)
        self.confirm(latest, relaxed, "prefer_direct")
        after = row(self.lin, self.uid)
        self.assertEqual(after["transfer_policy"], "prefer_direct")
        self.assertEqual(after["gross_kg"], "245.000")
        self.assertEqual(after["promise_due"], self.before["promise_due"])
        self.assertEqual(row(self.lin, self.other), self.bystander)
        self.assertFalse(any(r["current"] for r in self.rows("drafts")))

    def test_transfer_and_unproven_rates_cannot_be_checked(self):
        self.confirm(self.link, self.quote, "no_transfer")
        offers = {r["code"]: r for r in self.rows("compare")}
        self.assertEqual(set(offers), {"A-71", "B-29", "C-03"})
        self.assertIn("服务范围不同", offers["C-03"]["issues"])
        for code in ("A-71", "B-29"):
            with self.subTest(rate=code):
                rate = offers[code]
                request = {
                    "id": self.uid,
                    "version": row(self.lin, self.uid)["version"],
                    "link": rate["link"],
                    "reason": "按当前限制核价",
                }
                with self.assertRaises(Problem, msg=f"{code} 缺少满足全程禁转的有效依据"):
                    act(self.buyer, "buy.check", request)
                self.assertFalse(rate["eligible"])
                self.assertTrue(rate["issues"])
        self.assertFalse(any(r["current"] for r in self.rows("drafts")))
