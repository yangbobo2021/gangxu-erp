# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""An unsent, manually confirmed internal decision. Do not seed the target inquiry."""

from django.test import TestCase, override_settings
from core.contracts import Problem
from core.models import Event, Job
from dev.scenario import act, clock
from dev.journey import row, review
from runtime import intake
from modules.parties.models import Agreement
from modules.mailroom.models import Document
from .test_adopt import setup, pair, rows, edit, perform, message, choose
from .test_mr_evidence import receive, finish_identity, amend


def associate(person, uid, k):
    return act(
        person,
        "mail.link",
        dict(inquiry=uid, filename=f"MR-{k}.eml", reason="已有运价，仅核本次适用范围"),
    )


def pricing(buyer, uid):
    return {r["code"]: r for r in rows(buyer, "compare", object=uid)}


def versions(person, uid, offer):
    return edit(row(person, uid), link=offer["link"])


def calculate(p, uid, sale="868", save=True):
    buyer = p["zhou"]
    drafts = {}
    for k in ("A-71", "B-29"):
        offer = pricing(buyer, uid)[k]
        data = versions(buyer, uid, offer)
        act(buyer, "buy.check", data)
        if save:
            d = act(
                p["lin"],
                "draft.save",
                data | dict(sale=sale, valid_before=clock("18:00", 27).isoformat()),
            )
            drafts[k] = d["object"]
    return drafts


def select_data(buyer, uid, drafts):
    data = versions(buyer, uid, pricing(buyer, uid)["B-29"])
    return data | (dict(draft=drafts["B-29"], draft_version=1) if drafts else {})


@override_settings(GX_MR_RATES=True)
class SameTicket(TestCase):
    def setUp(self):
        self.p = setup()
        self.lin = self.p["lin"]
        self.buy = self.p["zhou"]
        intake.configure("SHA-A", enabled=True, model=False)
        self.folder = pair()
        self.uid = receive(self.p, self.folder)
        finish_identity(self.p, self.uid)
        clock("12:10", advance=True)
        for code in ["B", "C", "A"]:
            associate(self.buy, self.uid, code)

    def offer(self, code="B-29"):
        return pricing(self.buy, self.uid)[code]

    def test_no_broadening_and_exact_costs(self):
        with self.assertRaises(Problem):
            act(
                self.lin,
                "mail.link",
                dict(inquiry=self.uid, filename="01-LC184.eml", reason="误点旧批次"),
            )
        self.assertFalse(self.offer("C-03")["eligible"])
        self.assertEqual(self.offer("A-71")["cost"], "562.50")
        self.assertEqual(self.offer()["cost"], "627.60")
        self.assertEqual(str(self.offer()["chargeable"]), "217")
        with override_settings(GX_MR_RATES=False):
            self.assertFalse(pricing(self.buy, self.uid))
        with self.assertRaises(Problem):
            associate(self.lin, self.uid, "B-proof")
        Agreement.objects.filter(account__team_id="SHA-A").update(until=clock("12:09"))
        self.assertFalse(self.offer()["eligible"])
        with self.assertRaises(Problem):
            act(self.buy, "buy.check", versions(self.buy, self.uid, self.offer()))

    def test_change_reprices_explicit_target_only(self):
        old = calculate(self.p, self.uid)
        data = select_data(self.buy, self.uid, old)
        ticket = perform(self.buy, "buy.select", "preview", dict(data=data))["ticket"]
        for weight, cost in [(138, "627.60"), (125, "627.60"), (245, "706.00")]:
            self.folder.items.append(
                message("LC-184 补件", f"LC-184 本次毛重更正为 {weight} kg。LC-185 不变。")
            )
            intake.collect("SHA-A", self.folder)
            self.assertFalse(self.offer()["eligible"])
            with self.assertRaises(Problem):
                perform(self.buy, "buy.select", "commit", dict(ticket=ticket, data=data, key="obsolete"))
            amend(self.p, self.uid, weight)
            offer = self.offer()
            self.assertEqual(offer["cost"], cost)
            self.assertFalse(offer["checked"])
            self.assertFalse(any(d["current"] for d in rows(self.lin, "drafts", object=self.uid)))
            if weight != 245:
                calculate(self.p, self.uid, save=False)
        self.assertEqual(self.offer("A-71")["cost"], "632.50")
        latest = calculate(self.p, self.uid, "891.70")
        with self.assertRaises(Problem):
            act(self.buy, "buy.select", select_data(self.buy, self.uid, old))
        d = select_data(self.buy, self.uid, latest)
        receipt = act(self.buy, "buy.select", d, key="pick")
        self.assertEqual(receipt["object"], self.uid)
        chosen = [x for x in rows(self.lin, "drafts", object=self.uid) if x["selected"]]
        self.assertEqual([(x["id"], x["profit"]) for x in chosen], [(latest["B-29"], "185.70")])
        self.assertFalse(row(self.lin, self.uid)["replied_at"])
        self.assertEqual(Event.objects.filter(kind="selection").count(), 1)

    def test_without_a_draft_and_current_authorization(self):
        calculate(self.p, self.uid, save=False)
        act(self.buy, "buy.select", select_data(self.buy, self.uid, {}))
        self.assertTrue(self.offer()["selected"])
        self.assertFalse(rows(self.lin, "drafts", object=self.uid))
        Document.objects.filter(filename="MR-B.eml").update(raw=b"new")
        with self.assertRaises(Problem):
            self.offer()

    def test_expiry_and_returns_only_current_audited_checks(self):
        owner = self.lin
        job = act(
            owner,
            "buy.request",
            edit(row(owner, self.uid), to=self.buy.id, due_at=clock("13:00").isoformat()),
        )["object"]

        def respond(which):
            act(
                self.buy,
                "buy.respond",
                dict(id=job, version=Job.objects.get(pk=job).version, decision=which, reason="已核原件"),
            )

        respond("accept")
        calculate(self.p, self.uid, save=False)
        clock("18:00", 28, advance=True)
        self.assertFalse(self.offer()["eligible"])
        with self.assertRaises(Problem):
            respond("return")
        respond("release")

    def test_transfer_uses_current_document_only(self):
        self.folder.items.append(message("LC-184 补件", "LC-184 本次毛重更正为 245 kg。"))
        intake.collect("SHA-A", self.folder)
        amend(self.p, self.uid, 245)
        self.folder.items.append(message("LC-184 更改要求", "LC-184 全程禁止中转。"))
        intake.collect("SHA-A", self.folder)
        item = rows(self.lin)[0]
        doc = item["available"][-1]
        act(
            self.lin,
            "intake.confirm",
            edit(item, documents=[doc], choices=[choose("preference", "全程禁止中转", doc)]),
        )
        source = next(x for x in rows(self.lin, "mail", object=self.uid) if x["document"] == doc)
        review(self.lin, self.uid, source["id"], ["preference"], transfer_policy="no_transfer")
        self.assertFalse(self.offer()["eligible"] or self.offer("A-71")["eligible"])
        associate(self.buy, self.uid, "B-proof")
        self.assertTrue(self.offer()["eligible"])
        self.assertFalse(self.offer()["checked"] or self.offer("A-71")["eligible"])
