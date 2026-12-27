# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Positive checks on an actual handback and the next sales page."""

import json

from django.test import override_settings
from playwright.sync_api import expect

from modules.mailroom.models import Link
from . import ux_proof_decision
from .test_resume_web import TwoDesks


@override_settings(GX_MR_RATES=True)
class VisibleRates(TwoDesks):
    def test_sales_can_read_the_exclusion_without_the_withdrawn_original(self):
        ux_proof_decision.ProofDecision.prepare(self, "AB")
        excluded = self.review.locator(".batch-rate").filter(has_text="MR-C.eml")
        expect(excluded).to_have_count(1)
        expect(excluded).to_contain_text("C-03")

        terms = "Door delivery cannot be removed"
        expect(excluded).to_contain_text(terms)

        def withdrawn():
            link = Link.objects.select_related("document").get(
                inquiry=self.uid, document__filename="MR-C.eml", active=False
            )
            doc = link.document
            return str(link.pk), str(doc.pk), doc.sha, doc.filename, doc.mime_id, terms

        private = self.db(withdrawn)
        for code in ("A-71", "B-29"):
            self.check(code)
        self.reply("交回核价结果", "未采用 C-03，服务范围不同，缺安检费明细。")
        expect(self.review.locator(".help-row").first).to_contain_text("已交回")
        p = self.p
        p.goto(self.live_server_url + "/decisions/" + self.uid)
        status = p.locator(".decision-status")
        status.get_by_text("核价人交回说明", exact=True).click()
        expect(status).to_contain_text("未采用 C-03，服务范围不同")
        with p.expect_response(self.live_server_url + "/api/page") as fresh:
            p.goto(self.compare)
        r = fresh.value
        self.assertEqual(r.status, 200)
        self.assertEqual(r.request.method, "POST")
        self.assertEqual(r.request.post_data_json, {"inquiry": self.uid})
        data = r.json()
        self.assertEqual(data["me"]["id"], self.people["lin"].pk)
        self.assertEqual(data["me"]["role"], "sales")
        self.assertEqual(data["q"]["id"], self.uid)
        self.assertEqual(data["help"][0]["state"], "done")
        offers = p.locator(f'#work[data-inquiry="{self.uid}"] .compare button.offer[data-code]')
        expect(offers).to_have_count(2)
        self.assertEqual(sorted(v["code"] for v in data["rates"]), ["A-71", "B-29"])
        for code, cost in (("A-71", "632.50"), ("B-29", "706.00")):
            row = offers.filter(has_text=code)
            expect(row).to_be_visible()
            expect(row).to_contain_text(cost)
            rate = next(v for v in data["rates"] if v["code"] == code)
            self.assertEqual(rate["cost"], cost)
            expect(row).to_have_attribute("data-id", rate["link"])
        self.assertEqual((data["candidates"], data["supplements"]), ([], []))
        expect(p.locator(".batch-rate")).to_have_count(0)
        body = p.locator("body").text_content()
        payload = json.dumps(data, ensure_ascii=False)
        for identifier in private:
            self.assertNotIn(identifier, body)
            self.assertNotIn(identifier, payload)
        self.shot("sales-after-handback")
