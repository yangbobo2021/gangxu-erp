# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Independent membership, scoped facts and a signed non-material continuation."""

from unittest.mock import patch
from django.test import TestCase, override_settings

from core.access import principal
from core.contracts import Problem
from core.models import Receipt
from dev.journey import row
from dev.returned import returned, edit, read, letter
from dev.scenario import act, seed, clock
from runtime import operations
from modules.procurement.models import RateCheck


def revised_weight(p, uid):
    at = clock("12:10", 24)
    seller = p["lin"]
    act(
        p["su"],
        "intake.import",
        dict(
            message=letter("Re: LC-184", "LC-184 毛重改为 256 kg。", at),
            received_at=at,
            reason="核实本次改重",
        ),
    )
    i = next(r for r in read(seller, "intake") if r["inquiry"] == uid)
    doc = i["available"][-1]
    return act(
        seller,
        "intake.confirm",
        edit(
            i,
            "采用最新重量",
            documents=[doc],
            for_pricing=["gross_kg"],
            choices=[dict(field="gross_kg", value="256", source="body", mode="manual", document=doc)],
        ),
    )


@override_settings(GX_MR_RATES=True)
class Evidence(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.p = seed()
        cls.uid = returned(cls.p)
        cls.lin, cls.buyer = cls.p["lin"], cls.p["zhou"]
        cls.q = row(cls.lin, cls.uid)

    def test_one_profile_per_page_expires_on_return_error_and_switch_of_actor(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        from modules.mailroom import api as mail
        from modules.mailroom.models import Mailbox
        from runtime import workspace

        box = mail.mailbox
        with principal(self.lin.user) as a:
            with CaptureQueriesContext(connection) as reads:
                first = workspace.page(a, dict(inquiry=self.uid))
            configs = [s for s in reads if 'FROM "mailroom_mailbox"' in s["sql"]]
            self.assertEqual(len(configs), 1)
            self.assertFalse(first["me"]["can_prepare"])

            @box.one_read
            def nested(actor):
                self.assertTrue(box.configured(actor))
                with principal(self.p["b"].user) as outsider:
                    self.assertFalse(box.configured(outsider))
                raise ValueError("取消读取")

            with self.assertRaises(ValueError):
                nested(a)
            Mailbox.objects.filter(team_id=a.team).update(model=True)
            self.assertTrue(box.box(a).model)
            self.assertTrue(operations.identity(a)["can_prepare"])
            Mailbox.objects.filter(team_id=a.team).update(model=False)
            self.assertFalse(operations.identity(a)["can_prepare"])

    def follow(self, body, packing=False):
        at = clock("12:10", 24)
        act(
            self.p["su"],
            "intake.import",
            dict(message=letter("Re: LC-184", body, at, packing), received_at=at, reason="待核客户原信"),
        )
        i = next(r for r in read(self.lin, "intake") if r["inquiry"] == self.uid)
        return edit(i, "本人核对完整原信，仅问进度，未变更委托", document=i["available"][-1])

    def test_no_change_never_signs_again_or_revives_a_preview(self):
        initial = [x for x in read(self.buyer, "compare", object=self.uid) if x["checked"]]
        old = edit(
            self.q, "待核本票", link=initial[0]["link"], sale="908", valid_before=clock("16:00", 26)
        )
        records = list(RateCheck.objects.order_by("link").values())
        with principal(self.lin.user) as a:
            ticket = operations.execute(a, "draft.save", "preview", dict(data=old))["ticket"]
        req = self.follow("LC-184 请告诉我报价进度，谢谢。")
        self.assertFalse(any(x["checked"] for x in read(self.buyer, "compare", object=self.uid)))
        with self.assertRaises(Problem):
            act(self.p["su"], "intake.unchanged", req)
        result = act(self.lin, "intake.unchanged", req)
        self.assertTrue(any(c["kind"] == "link" for c in result["effects"]))
        self.assertEqual(
            [x for x in read(self.buyer, "compare", object=self.uid) if x["checked"]], initial
        )
        self.assertEqual(records, list(RateCheck.objects.order_by("link").values()))
        self.assertGreater(row(self.lin, self.uid)["version"], self.q["version"])
        with principal(self.lin.user) as a:
            with self.assertRaises(Problem):
                operations.execute(a, "draft.save", "commit", dict(data=old, ticket=ticket, key="stale"))
        self.assertEqual(Receipt.objects.filter(action="intake.unchanged").count(), 1)

    def test_only_the_last_revision_in_a_multi_object_receipt_prepares_again(self):
        from core.models import Run
        from runtime import preparation, intake

        intake.configure("SHA-A", enabled=True, model=True, reason="虚构资料")
        act(
            self.lin,
            "work.delegate",
            dict(until=clock("13:00", 24), automatic=True, reason="有新情况重新准备"),
        )
        older = list(Receipt.objects.filter(action="intake.confirm").values_list("result", flat=True))
        chaser = self.follow("LC-184 请告诉我报价进度，谢谢。")
        act(self.lin, "intake.unchanged", chaser)
        self.assertFalse(Run.objects.exists())
        req = self.follow("LC-184 毛重改为 345 kg。")
        document = req.pop("document")
        update = req | dict(
            reason="核对这次改重",
            documents=[document],
            for_pricing=["gross_kg"],
            choices=[
                dict(field="gross_kg", value="345", source="body", mode="manual", document=document)
            ],
        )
        receipt = act(self.lin, "intake.confirm", update)
        self.assertEqual(receipt["kind"], "link")
        self.assertGreaterEqual(sum(e["kind"] == "inquiry" for e in receipt["effects"]), 1)
        job = Run.objects.get()
        self.assertEqual(job.actor_id, self.lin.pk)
        self.assertEqual(job.request["trigger"], receipt["receipt"])
        self.assertEqual(job.request["question"], preparation.REASSESS)
        with principal(self.lin.user) as a:
            preparation.react(a, receipt)
            for previous in older:
                preparation.react(a, previous)
        self.assertEqual(Run.objects.count(), 1)
        self.assertEqual(row(self.lin, self.uid)["gross_kg"], "345.000")

    def test_investigation_and_delegation_share_the_explicit_scope(self):
        from runtime import intake, assistance, preparation
        from modules.procurement.models import RateHelp
        from runtime.operations import execute
        from .test_work_preparation import Fixed

        intake.configure("SHA-A", enabled=True, model=True, reason="仅虚构资料")
        revised_weight(self.p, self.uid)
        links = {r["code"]: r["link"] for r in read(self.lin, "compare", object=self.uid)}
        before = RateHelp.objects.count()
        act(
            self.lin,
            "work.delegate",
            dict(until=clock("13:40", 24), automatic=False, reason="仅限内部准备"),
        )
        with principal(self.lin.user) as a:
            first = preparation.start(
                a, dict(inquiry=self.uid, question="这次只核乙", key="inspect-one")
            )
        port = Fixed(
            [
                dict(intent="inspect", codes=["B-29"], sources=["rate.linked"]),
                dict(conclusion="verified", citations=["rate.linked"], focus="B-29"),
            ]
        )
        assistance.work_once(port)
        assistance.work_once(port)
        with principal(self.lin.user) as a:
            progress = preparation.progress(a, dict(id=first["id"]))
            self.assertEqual(progress["state"], "ready", progress)
            proposal = progress["result"]
            self.assertEqual(proposal["targets"], [links["B-29"]])
            self.assertEqual(
                [i["code"] for i in port.calls[-1][1]["findings"][0]["value"]["items"]], ["B-29"]
            )
            data = edit(
                row(self.lin, self.uid), proposal["text"], to=self.buyer.pk, due_at=clock("12:42", 24)
            )
            for override in (
                {},
                dict(targets=[links["A-71"]]),
                dict(targets=list(links.values())),
            ):
                with self.assertRaises(Problem):
                    execute(
                        a, "buy.request", "preview", dict(preparation=first["id"], data=data | override)
                    )
            body = dict(preparation=first["id"], data=data | dict(targets=proposal["targets"]))
            preview = execute(a, "buy.request", "preview", body)
            self.assertEqual(RateHelp.objects.count(), before)
            rec = execute(
                a, "buy.request", "commit", body | dict(ticket=preview["ticket"], key="deliver-one")
            )
        self.assertEqual(
            list(RateHelp.objects.get(pk=rec["object"]).scope["fixed"]), proposal["targets"]
        )
        self.assertEqual(RateHelp.objects.count(), before + 1)

    def test_new_weight_cannot_be_declared_a_chaser(self):
        req = self.follow("LC-184 还需要多久？毛重改为 345 kg。")
        with self.assertRaises(Problem):
            act(self.lin, "intake.unchanged", req)
        self.assertTrue(row(self.lin, self.uid)["holds"])
        self.assertFalse(any(x["checked"] for x in read(self.buyer, "compare", object=self.uid)))

    def test_authorized_minimum_requires_independent_source_membership(self):
        outcome = read(self.buyer, "evidence", object=self.uid)
        by_id = {f["source"]: f for f in outcome}
        result = by_id["rate.total"]
        self.assertEqual((result["state"], result["value"]["minimum"]), ("verified", "632.50"))
        self.assertTrue(result["origins"])
        with patch("modules.mailroom.api.inventory", return_value=None):
            results = {f["source"]: f for f in read(self.buyer, "evidence", object=self.uid)}
            self.assertEqual(results["rate.total"]["state"], "unknown")
            self.assertNotIn("minimum", results["rate.total"]["value"])
            self.assertTrue(any(r["checked"] for r in read(self.buyer, "compare", object=self.uid)))
        with self.assertRaises(Problem):
            read(self.p["tang"], "evidence", object=self.uid)
        with principal(self.lin.user) as a:
            doc = operations.catalog(a, {})
        self.assertIn("rate.total", doc["sources"])
        self.assertNotIn("rate.original", doc["sources"])

    def test_same_first_page_later_quote_ties_then_changes_minimum(self):
        from django.conf import settings
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from hashlib import sha256
        from shutil import copyfile
        from modules.mailroom import api as mail

        def page():
            with principal(self.buyer.user) as a:
                return operations.query(a, dict(topic="compare", object=self.uid, limit=1))

        def result():
            return read(self.buyer, "evidence", object=self.uid, where={"source": "rate.total"})[0]

        baseline = page()
        self.assertFalse(baseline["complete"])
        with principal(self.buyer.user) as a:
            refs = list(mail.inventory(a, self.uid))
        with patch("modules.mailroom.api.inventory", return_value=refs[:-1] + [refs[0]]):
            self.assertEqual(result()["state"], "unknown")
        with TemporaryDirectory() as folder:
            first = settings.GX_SOURCE_DIR
            for f in settings.GX_RATE_FILES:
                copyfile(first / f, Path(folder) / f)
            approved = dict(settings.GX_MAIL_BATCH)
            files = set(settings.GX_RATE_FILES)
            for n, price in ((72, "2.50"), (73, "2.00")):
                name = f"MR-{n}.eml"
                raw = (
                    (first / "MR-A.eml")
                    .read_bytes()
                    .replace(b"A-71", f"A-{n}".encode())
                    .replace(b"a71-mr", f"a{n}-mr".encode())
                    .replace(b"10:50:00", b"11:00:00")
                    .replace(b"2.50", price.encode())
                )
                (Path(folder) / name).write_bytes(raw)
                approved[name] = sha256(raw).hexdigest()
                files.add(name)
                with self.settings(
                    GX_SOURCE_DIR=Path(folder), GX_MAIL_BATCH=approved, GX_RATE_FILES=files
                ):
                    self.assertEqual(result()["state"], "unknown")
                    act(self.buyer, "mail.link", dict(inquiry=self.uid, filename=name, reason="新一行"))
                    current = page()
                    self.assertEqual(current["rows"], baseline["rows"])
                    self.assertGreater(current["total"], baseline["total"])
                    fact = result()
                    self.assertEqual(fact["value"]["codes"], ["A-71", "A-72"] if n == 72 else ["A-73"])
                    self.assertEqual(fact["value"]["minimum"], "632.50" if n == 72 else "510.00")
                    self.assertFalse(fact["value"]["checked"])

    def test_personal_status_rebuild_and_no_duplicate_after_repeated_ticks(self):
        from runtime import notices, tracking

        def status(m):
            with principal(m.user) as a:
                return [i for i in notices.list_work(a, {})["items"] if i["key"] == self.uid]

        self.assertEqual(status(self.lin)[0]["state"], "todo")
        self.assertEqual(status(self.buyer)[0]["state"], "done")
        self.assertFalse(status(self.p["tang"]))
        req = self.follow("LC-184 毛重改为 345 kg。")
        tracking.tick(self.lin.team_id)
        tracking.tick(self.lin.team_id)
        items = status(self.lin)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["path"], "/inbox/" + req["id"])
        self.assertNotIn("345", str(status(self.p["xu"])))

    def test_disabling_a_source_stops_lookup_and_discovery(self):
        with self.settings(GX_DISABLED_SOURCES={"rate.total"}):
            with principal(self.buyer.user) as a:
                self.assertNotIn("rate.total", operations.catalog(a, {})["sources"])
            self.assertNotIn(
                "rate.total", [x["source"] for x in read(self.buyer, "evidence", object=self.uid)]
            )
