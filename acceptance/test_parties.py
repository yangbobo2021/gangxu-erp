# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from datetime import timedelta
from django.test import TestCase

from dev.scenario import seed, act, attach, clock, intake
from core.contracts import Problem
from .test_inquiry import post, session


class PartyTerms(TestCase):
    def setUp(self):
        self.su = seed()["su"]
        self.c = session(self.su)
        self.uid = act(self.su, "inquiry.register", intake())["object"]
        self.source = attach(self.su, self.uid, 1)["object"]

    def inspect(self, uid=None):
        return post(self.c, "query", topic="party", object=uid or self.uid).json()["rows"][0]

    def confirm(self):
        return act(
            self.su,
            "party.confirm",
            {"inquiry": self.uid, "link": self.source, "reason": "核对授权和付款人"},
        )

    def test_same_name_and_revoked_contact(self):
        from modules.parties.models import Contact

        row = self.inspect()
        self.assertFalse(row["confirmed"])
        self.assertEqual(row["payer"], "A-017")
        self.confirm()
        self.assertTrue(self.inspect()["confirmed"])
        Contact.objects.filter(account__team_id="SHA-A").update(enabled=False)
        self.assertFalse(self.inspect()["confirmed"])
        self.assertEqual(self.inspect()["owner"], "苏禾")
        with self.assertRaises(Problem):
            self.confirm()
        self.assertTrue(Contact.objects.get(account__team_id="SHA-B").enabled)

    def test_scoped_exception_then_expiry(self):
        from modules.parties.models import Agreement, Account

        self.confirm()
        a = Account.objects.get(team_id="SHA-A", code="A-017")
        payer = Account.objects.create(team_id="SHA-A", code="P-022", name="示例付款方")
        Agreement.objects.create(
            account=a,
            payer=payer,
            version=2,
            scope="LC-184",
            start=clock("10:20"),
            until=clock("10:31"),
            basis="本次代付测试",
        )
        self.assertFalse(self.inspect()["confirmed"])
        self.confirm()
        self.assertEqual(self.inspect()["payer"], "P-022")
        other = act(self.su, "inquiry.register", intake() | {"reference": "LC-185"})["object"]
        self.assertEqual(self.inspect(other)["payer"], "A-017")
        clock("10:31", advance=True)
        self.assertEqual(self.inspect()["payer"], "A-017")
        self.assertFalse(self.inspect()["confirmed"])
        Agreement.objects.filter(account=a).update(until=clock("10:30") - timedelta(seconds=1))
        self.assertIsNone(self.inspect()["payer"])
        with self.assertRaises(Problem):
            self.confirm()

    def test_wrong_customer_reference_and_removed_proof(self):
        other = act(self.su, "inquiry.register", intake() | {"reference": "LC-185"})["object"]
        wrong = attach(self.su, other, 1)["object"]
        with self.assertRaises(Problem):
            act(self.su, "party.confirm", {"inquiry": other, "link": wrong, "reason": "核对来件"})
        self.confirm()
        act(self.su, "mail.unlink", {"id": self.source, "version": 1, "reason": "撤销映射"})
        self.assertFalse(self.inspect()["confirmed"])
