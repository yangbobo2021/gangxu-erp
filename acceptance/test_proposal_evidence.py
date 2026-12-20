# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Business-visible effects of imprecise source quotations and invalid tools."""

from django.test import TestCase, override_settings
from playwright.sync_api import expect

from core.access import principal
from core.models import Receipt
from dev.scenario import act, attach, intake, seed
from runtime import assistance, cowork

from .browser import Browser
from .doubles import Reply
from .transfer import incoming


def candidate(field, value, quote):
    return {"field": field, "value": value, "source": "body", "quote": quote}


class AnchorOnPage(Browser):
    @override_settings(GX_HIDDEN=set())
    def test_contact_across_line_break_still_opens_the_unchanged_original(self):
        def prepare():
            su = self.people["su"]
            uid = act(su, "inquiry.register", intake())["object"]
            attach(su, uid, 13)

        self.db(prepare)
        self.login("su")
        p = self.p
        p.locator(".record").click()
        self.button("客户原件")
        self.button("提取候选")
        expect(p.locator(".extraction")).to_have_attribute("data-state", "queued")
        core = Reply({"items": [candidate("contact", "何澄", "何澄 岚川纸品")]})
        self.assertTrue(self.db(lambda: assistance.work_once(core)))
        expect(p.locator(".extraction")).to_have_attribute("data-state", "ready")
        expect(p.locator(".extraction")).to_contain_text("120 / 125")
        body = p.locator("[data-section=body]")
        original = body.text_content()
        p.locator(".candidate").filter(has_text="何澄").click(timeout=2100)
        self.assertEqual(body.locator("mark").text_content(), "何澄\n岚川纸品")
        self.assertEqual(body.text_content(), original)
        self.shot("intact-signature")


class Evidence(TestCase):
    def setUp(self):
        self.member = seed()["su"]
        self.uid = act(self.member, "inquiry.register", intake())["object"]

    def run_job(self, payload, worker):
        before = Receipt.objects.count()
        with principal(self.member.user) as a:
            job = assistance.start(a, {"inquiry": self.uid, "key": "one"} | payload)
        self.assertTrue(assistance.work_once(worker))
        self.assertFalse(assistance.work_once(worker))
        with principal(self.member.user) as a:
            result = assistance.progress(a, {"id": job["id"]})
        self.assertEqual(before, Receipt.objects.count())
        return result

    def extract(self, text, *items):
        doc = incoming(self.member, self.uid, text, at="10:18")
        reply = Reply({"items": items})
        job = self.run_job({"intent": "extract", "link": doc}, reply)
        self.assertEqual(job["state"], "ready")
        return job["result"]

    @override_settings(GX_HIDDEN=set())
    def test_packing_list_totals_keep_their_column_and_page(self):
        doc = attach(self.member, self.uid, 13)["object"]

        def pdf(field, value):
            return {"field": field, "value": value, "source": "p1", "quote": "Total 15 125.00 1.30"}

        reply = Reply(
            {
                "items": [
                    pdf("boxes", "15"),
                    pdf("volume_cbm", "1.30"),
                    pdf("gross_kg", "125.00"),
                    pdf("gross_kg", "15"),
                ]
            }
        )
        job = self.run_job({"intent": "extract", "link": doc}, reply)
        data = job["result"]
        self.assertEqual(
            {(c["field"], c["page"]) for c in data["items"]},
            {("boxes", 1), ("volume_cbm", 1), ("gross_kg", 1)},
        )
        self.assertEqual([c["value"] for c in data["invalid"]], ["15"])
        self.assertEqual({float(v) for v in data["conflicts"]["gross_kg"]}, {120, 125})

    def test_unique_signed_name_preserves_exact_offset(self):
        text = "LC-184 补件\n邹林\t \n蓝桥制造"
        result = self.extract(text, candidate("contact", "邹林", "邹林 蓝桥制造"))
        (item,) = result["items"]
        self.assertEqual(item["quote"], "邹林\t \n蓝桥制造")
        self.assertEqual(item["offset"], text.index("邹林"))

    def test_two_matching_places_may_not_be_guessed(self):
        result = self.extract(
            "LC-184\n邹林\t蓝桥制造\n邹林\n蓝桥制造", candidate("contact", "邹林", "邹林 蓝桥制造")
        )
        self.assertEqual(result["items"], [])
        self.assertIn("contact", result["missing"])

    def test_no_substituted_signer_or_weight_from_another_line(self):
        result = self.extract(
            "LC-184\n原毛重 120 kg\n更正毛重 1120 kg\n何澄\n岚川纸品",
            candidate("gross_kg", "120", "更正毛重 1120 kg"),
            candidate("contact", "何澄", "何澄 岚川制造"),
            candidate("contact", "何澄", "何澄岚川纸品"),
        )
        self.assertEqual(result["items"], [])
        self.assertEqual(len(result["invalid"]), 3)
        self.assertIn("gross_kg", result["conflicts"])

    def test_no_join_across_page_break(self):
        result = self.extract("LC-184\n邹林\f蓝桥制造", candidate("contact", "邹林", "邹林 蓝桥制造"))
        self.assertFalse(result["items"])
        self.assertIn("contact", result["missing"])

    def test_diagnostics_show_only_known_fields(self):
        msg = "哪些回价符合客户要求"
        with principal(self.member.user) as a:
            view = cowork.resume(a, {"inquiry": self.uid})
        plan = Reply(
            {
                "goals": [{"part": msg, "tasks": ["不可展示的回答"]}],
                "columns": ["cost"] * 7,
                "不可展示的名字": "不可展示的值",
            }
        )
        result = self.run_job(
            {
                "intent": "plan",
                "question": msg,
                "tab": "summary",
                "basis": view["basis"],
                "revision": view["revision"],
            },
            plan,
        )
        self.assertEqual(result["state"], "failed")
        self.assertEqual(plan.calls, 1)
        self.assertEqual(result["invocation"]["core"], "controlled")
        self.assertNotIn("不可展示", str(result))
        self.assertIn("任务类型", result["detail"])
        self.assertIn("最多 6 列", result["detail"])
        self.assertIn("未声明", result["detail"])
        self.assertNotIn("result", result)
