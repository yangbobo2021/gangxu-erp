# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
import json

from playwright.sync_api import expect
from core.models import Event, Receipt
from dev.journey import offered, make_drafts, row
from dev.scenario import act, attach, clock
from runtime.assistance import work_once
from .browser import Browser
from .doubles import Reply
from .transfer import read


class VisibleOwner(Browser):
    def test_different_checkers_in_browser_without_reassigning_owner(self):
        def prepare():
            uid, _ = offered(self.people)
            lead = self.people["chen"]
            a = next(r for r in read(lead, uid, "compare") if r["code"] == "A-71")
            act(
                lead,
                "buy.check",
                {
                    "id": uid,
                    "version": row(lead, uid)["version"],
                    "link": a["link"],
                    "reason": "临时代理核甲",
                },
            )
            make_drafts(self.people, uid)
            return uid

        uid = self.db(prepare)
        before = self.db(Receipt.objects.count)

        def ask(who, p):
            self.login(who, p)
            p.locator(".record").filter(has_text="LC-184").click()
            self.button("询价助手", p)
            q = "这票谁来跟进和核价？"
            p.get_by_label("交代工作").fill(q)
            self.button("提问", p)
            turn = p.locator(".turn").last
            expect(turn).to_have_attribute("data-state", "queued")
            reply = Reply(
                {
                    "goals": [{"part": q, "tasks": ["owner"]}],
                    "tab": "summary" if who == "tang" else "compare",
                }
            )
            self.assertTrue(self.db(lambda: work_once(reply)))
            expect(turn).to_contain_text("页面已核对")
            expect(turn).to_contain_text("林悦")
            return turn.inner_text(), json.loads(reply.last)

        text, facts = ask("lin", self.p)
        self.assertIn("A-71 · 陈岚", text)
        self.assertIn("B-29 · 周明", text)
        self.assertIn("checked_by", facts["fields"])
        self.assertEqual(
            {r["code"]: r["checked_by"] for r in facts["offers"]},
            {"A-71": "陈岚", "B-29": "周明", "C-03": None},
        )
        expect(self.p.locator("[data-panel=costs]")).to_contain_text("陈岚")
        self.shot("checker-owner")
        restricted, view = ask("tang", self.new_page())
        for token in ("checked_by", "周明", "陈岚", "A-71", "B-29"):
            self.assertNotIn(token, restricted + str(view))
        self.assertEqual(before, self.db(Receipt.objects.count))

        def change():
            clock("11:30", advance=True)
            attach(self.people["lin"], uid, 10)
            self.assertFalse(any(r["checked_by"] for r in read(self.people["lin"], uid, "compare")))
            self.assertEqual(
                set(Event.objects.filter(kind="rate_check").values_list("actor_label", flat=True)),
                {"陈岚", "周明"},
            )

        self.db(change)
