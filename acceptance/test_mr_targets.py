# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Read model, assistant proposal, actual DOM, receipt and reopening must agree."""

from django.test import TestCase, override_settings
from playwright.sync_api import expect

from core.contracts import Problem
from core.models import Receipt
from dev.scenario import clock
from runtime import assistance, cowork, intake
from . import test_cowork
from .browser import Browser
from .doubles import Reply
from .test_adopt import pair, rows, message
from .test_mr_evidence import receive, finish_identity, amend
from .test_mr_pricing import associate, calculate

WORDING = "这次补件改的是哪票？请定位毛重原话。以前的内部稿还能用吗？"
FIND = {
    "goals": [
        {"part": "Q1", "tasks": ["source"]},
        {"part": "Q2", "tasks": ["source"]},
        {"part": "Q3", "tasks": ["changes", "compare"]},
    ],
    "tab": "sources",
}
QUESTION = "乙调整前后成本和毛利各差多少？请打开新版。"
COMPARE = {
    "goals": [{"part": "Q1", "tasks": ["changes"]}, {"part": "Q2", "tasks": ["open"]}],
    "tab": "drafts",
    "codes": ["B-29"],
}


def scenario(people, *, apply=False):
    intake.configure("SHA-A", enabled=True, model=False)
    folder = pair()
    uid = receive(people, folder)
    finish_identity(people, uid)
    clock("12:10", advance=True)
    for code in ("B", "C", "A"):
        associate(people["zhou"], uid, code)
    before = calculate(people, uid)
    folder.items.append(message("Re: LC-185", "LC-185 照旧。只改 LC-184，毛重以 245 kg 为准。"))
    intake.collect("SHA-A", folder)
    pk = next(m["available"][0] for m in rows(people["lin"]) if m["inquiry"] == uid)
    if apply:
        amend(people, uid, 245)
        return uid, before, calculate(people, uid), folder
    return uid, before, pk, folder


@override_settings(GX_MR_RATES=True)
class ActualObject(TestCase):
    ask = test_cowork.Collaboration.ask
    use = test_cowork.Collaboration.use

    def setUp(self):
        from .test_channel import setup

        self.people = setup()

    def test_pending_scope_authority_fragment_and_invalidation(self):
        self.uid, _, pk, _ = scenario(self.people)
        before = Receipt.objects.count()
        r, engine = self.ask(FIND, WORDING)
        result = r["result"]
        view = result["view"]
        self.assertEqual(view["origin"], pk)
        self.assertIn("LC-184", str(result["cards"]))
        self.assertIn("245 kg", str(result["cards"]))
        self.assertIn("待核", str(result["cards"]))
        self.assertIn("不可沿用", str(result["cards"]))
        self.assertNotIn("245 kg", engine.last)
        self.assertEqual(view["tab"], "sources")
        bad = dict(view, fragment=dict(view["fragment"], start=0))
        with self.assertRaises(Problem):
            self.use(cowork.land, {"id": r["id"], "observed": bad})
        other, _ = self.ask(FIND, WORDING, "other", "zhou")
        self.assertNotIn("245 kg", str(other))
        self.assertNotEqual(other["result"]["view"]["tab"], "sources")
        self.assertTrue(other["result"]["unanswered"])
        self.assertEqual(before, Receipt.objects.count())
        amend(self.people, self.uid, 245)
        with self.assertRaises(Problem):
            self.use(cowork.land, {"id": r["id"], "observed": view})

    def test_two_changes_need_a_distinct_choice(self):
        self.uid, _, _, folder = scenario(self.people)
        folder.items.append(message("Re: LC-184", "LC-184 毛重再改到 225 kg。"))
        intake.collect("SHA-A", folder)
        job, _ = self.ask(FIND, WORDING)
        self.assertTrue(job["result"]["unanswered"])
        self.assertIsNone(job["result"]["view"]["origin"])

    def test_explicit_edition_is_not_the_newest_one(self):
        self.uid, old, _, _ = scenario(self.people, apply=True)
        run, _ = self.ask(COMPARE, "核对甲与乙的前后两版。请打开乙第1版。")
        self.assertEqual(run["result"]["view"]["draft"]["id"], old["B-29"])
        absent, _ = self.ask(COMPARE, "核对乙。打开乙第9版。", "missing")
        self.assertNotIn("result", absent)

    def test_two_typed_versions_cannot_share_a_page_ack(self):
        self.uid, old, new, _ = scenario(self.people, apply=True)
        before = Receipt.objects.count()
        job, _ = self.ask(COMPARE, QUESTION)
        result = job["result"]
        self.assertIn("+78.40", str(result["cards"]))
        self.assertIn("-78.40", str(result["cards"]))
        self.assertNotIn("A-71", str(result["cards"]))
        proposal = result["view"]
        self.assertEqual(proposal["draft"], {"id": new["B-29"], "version": 1, "sequence": 2})
        for error in (dict(id=old["B-29"], sequence=1), dict(id=new["A-71"]), dict(version=2)):
            bad = dict(proposal, draft=proposal["draft"] | error)
            with self.assertRaises(Problem):
                self.use(cowork.land, {"id": job["id"], "observed": bad})
        ack = self.use(cowork.land, {"id": job["id"], "observed": proposal})
        self.assertEqual(ack["draft"], proposal["draft"])
        self.assertEqual(before, Receipt.objects.count())


@override_settings(GX_MR_RATES=True)
class VisibleTarget(Browser):
    def open(self, apply=False):
        uid, _, target, _ = self.db(lambda: scenario(self.people, apply=apply))
        self.login("lin")
        self.p.goto(self.live_server_url + "/inquiries/" + uid + "#drafts")
        expect(self.p.locator(".draft-row").first).to_be_visible()
        return target

    def ask(self, text, data):
        before = self.db(Receipt.objects.count)
        self.button("询价助手")
        self.p.get_by_label("交代工作").fill(text)
        self.button("提问")
        turn = self.p.locator(".turn").last
        expect(turn).to_have_attribute("data-state", "queued")
        self.assertTrue(self.db(lambda: assistance.work_once(Reply(data))))
        expect(turn).to_contain_text("页面已核对")
        self.assertEqual(before, self.db(Receipt.objects.count))
        return turn

    def test_unlinked_body_in_place_without_formal_adoption(self):
        document = self.open()
        turn = self.ask(WORDING, FIND)
        expect(turn).to_contain_text("LC-184")
        for step in range(2):
            if step:
                self.p.reload()
            origin = self.p.locator(".original")
            expect(origin).to_have_attribute("data-origin", document)
            expect(origin.locator("mark")).to_contain_text("245 kg")
            self.assertNotIn("185", origin.locator("mark").inner_text())
            expect(origin.get_by_role("link", name="下载原始邮件")).to_have_attribute(
                "href", "/api/intake-original/" + document + "/0"
            )

    def test_reopen_pinned_version_from_different_row(self):
        new = self.open(apply=True)
        panel = self.p.locator("aside[data-draft]")
        others = self.p.locator(".draft-row[data-id='" + new["A-71"] + "']")
        others.click()
        expect(panel).to_have_attribute("data-draft", new["A-71"])
        turn = self.ask(QUESTION, COMPARE)
        expect(turn).to_contain_text("+78.40")
        expect(panel).to_have_attribute("data-draft", new["B-29"])
        expect(panel).to_contain_text("B-29 · 第 2 版")
        expect(panel.locator(".diff")).to_contain_text("78.40")
        others.click()
        turn.get_by_role("button", name="看草稿").first.click()
        expect(panel).to_have_attribute("data-draft", new["B-29"])
        self.p.reload()
        expect(panel).to_have_attribute("data-draft", new["B-29"])
