# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""A seller, a reviewer and the inquiry assistant must refer to the very same original."""

from hashlib import sha256
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory

from django.conf import settings
from django.test import TestCase, override_settings

from core.models import Receipt
from dev.returned import read
from dev.scenario import act
from runtime import cowork, workspace
from . import test_cowork, test_quote_review
from .test_mr_pricing import associate


@override_settings(GX_MR_RATES=True)
class QuoteReference(test_quote_review.ReviewFixture, TestCase):
    ask = test_cowork.Collaboration.ask
    use = test_cowork.Collaboration.use

    def setUp(self):
        self.prepare()
        self.people = self.p

    def remove(self, code):
        option = next(o for o in self.decision(self.lin)["options"] if o["code"] == code)
        act(self.buyer, "mail.unlink", dict(id=option["link"], version=1, reason="核对关联范围"))

    def test_reference_survives_removal_reorder_preview_and_handoff(self):
        self.remove("A-71")
        target = self.order["link"]
        for expected in ({"B-29": "乙", "C-03": "丙"}, {"B-29": "乙"}):
            for who, person in (("lin", self.lin), ("zhou", self.buyer)):
                options = self.decision(person)["options"]
                self.assertEqual({o["code"]: o["label"] for o in options}, expected)
                b = next(o for o in options if o["label"] == "乙")
                self.assertEqual(b["link"], target)
                docs = read(person, "mail", object=self.uid)
                board = self.use(workspace.board, {"inquiry": self.uid}, who)
                self.assertEqual(board["item"]["options"], options)
                self.assertEqual(board["docs"], docs)
                self.assertEqual([board["q"]], read(person, "inquiry", object=self.uid))
                original = next(m for m in docs if m["id"] == target)
                self.assertEqual((original["filename"], original["version"]), ("MR-B.eml", 1))
            state, _ = self.ask(key=str(len(expected)))
            self.assertEqual(state["result"]["view"]["working"]["link"], target)
            if len(expected) == 2:
                self.remove("C-03")
        self.invite()
        scope = self.decision(self.buyer)["review"]["scope"]
        self.assertEqual(
            (scope["link"], scope["code"], scope["draft"]), (target, "B-29", self.order["draft"])
        )
        self.assertEqual((scope["label"], scope["link_version"]), ("乙", 1))
        associate(self.buyer, self.uid, "A")
        options = self.decision(self.buyer)["options"]
        self.assertEqual({o["label"]: o["verified"] for o in options}, {"甲": False, "乙": True})
        self.assertEqual(self.decision(self.buyer)["review"]["scope"], scope)

    def test_changing_views_does_not_make_an_assistant_prefill_a_manual_edit(self):
        response, _ = self.ask()
        view = response["result"]["view"]
        self.assertEqual(view["working"]["link"], self.order["link"])
        landed = self.use(cowork.land, dict(id=response["id"], observed=view))
        self.use(
            cowork.sync,
            dict(
                inquiry=self.uid,
                basis=landed["basis"],
                revision=landed["revision"],
                view=dict(tab="summary", working=view["working"]),
            ),
        )
        self.remove("A-71")
        desk = self.use(workspace.board, dict(inquiry=self.uid))["desk"]
        self.assertTrue(desk["stale"])
        self.assertNotIn("prior_edit", desk)

    def test_account_and_inquiry_identifiers_do_not_substitute_for_a_supplier_quote(self):
        before = Receipt.objects.count()
        for index, ref in enumerate((self.q["reference"], self.q["customer_code"])):
            question = f"客户 {ref} 的这票由谁核价"
            plan = dict(goals=[dict(part=question, tasks=["owner"])], tab="history")
            state, _ = self.ask(plan, question, "owner" + str(index))
            self.assertIn("周明", str(state["result"]["cards"]))
        for index, target in enumerate((self.q["customer_code"], "A-9999")):
            question = f"给{target}预填售价 868"
            plan = dict(
                goals=[dict(part=question, tasks=["prefill"])],
                tab="compare",
                prefill_code="B-29",
                sale="868",
            )
            state, _ = self.ask(plan, question, "edit" + str(index))
            self.assertNotIn("result", state)
            self.assertIn("指定完整报价号", state["detail"])
        self.assertEqual(Receipt.objects.count(), before)

    def test_missing_or_ambiguous_alias_does_not_authorize_the_model_fallback(self):
        self.remove("A-71")
        proposal = dict(test_cowork.PROPOSAL, prefill_code="B-29")
        before = Receipt.objects.count()
        for absent in ("甲", "A-71"):
            goals = [dict(g, part=g["part"].replace("乙", absent)) for g in proposal["goals"]]
            state, _ = self.ask(
                proposal | {"goals": goals}, test_cowork.ASK.replace("乙", absent), absent
            )
            self.assertNotIn("result", state)
            self.assertIn("指定完整报价号", state["detail"])
        self.assertEqual(Receipt.objects.count(), before)
        with TemporaryDirectory() as folder:
            root = copytree(settings.GX_SOURCE_DIR, Path(folder) / "sample")
            raw = (root / "MR-B.eml").read_bytes().replace(b"b29-mr@", b"other-mr@")
            filename = "MR-revised.eml"
            (root / filename).write_bytes(raw)
            with self.settings(
                GX_SOURCE_DIR=root,
                GX_RATE_FILES=settings.GX_RATE_FILES | {filename},
                GX_MAIL_BATCH=settings.GX_MAIL_BATCH | {filename: sha256(raw).hexdigest()},
            ):
                associate(self.buyer, self.uid, "revised")
                versions = [o for o in self.decision(self.lin)["options"] if o["code"] == "B-29"]
                self.assertEqual(len({o["link"] for o in versions}), 2)
                self.assertFalse(
                    any(o["verified"] or o["label"] in ("甲", "乙", "丙") for o in versions)
                )
                before = Receipt.objects.count()
                state, _ = self.ask(proposal, test_cowork.ASK, "ambiguous")
                self.assertNotIn("result", state)
                self.assertIn("指定完整报价号", state["detail"])
                self.assertEqual(Receipt.objects.count(), before)
