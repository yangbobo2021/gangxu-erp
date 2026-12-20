# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Hand off evidence without following a thread across inquiries."""

from django.test import TestCase
from playwright.sync_api import expect

from dev.journey import offered, row
from dev.scenario import clock, seed
from .browser import Browser
from .transfer import incoming, read


class DeliveryNotice(TestCase):
    def test_send_documents_and_customs_only(self):
        people = seed()
        uid, _ = offered(people)
        clock("13:00", advance=True)
        owner = people["lin"]
        incoming(owner, uid, "LC-184 请增加清关服务。请发送资料给我，无需派送。")
        notice = row(owner, uid)["holds"][0]["clarification"]
        self.assertIn("不能使用原回价", notice)
        self.assertNotIn("送仓地址", notice)


class SourceHandOff(Browser):
    def test_notice_is_local_to_the_selected_inquiry(self):
        def prepare():
            uid, other = offered(self.people)
            owner = self.people["lin"]
            clock("13:00", advance=True)
            before = row(owner, other)
            parent = next(
                m["message_id"] for m in read(owner, other, "mail") if m["category"] == "client"
            )
            local = next(m["message_id"] for m in read(owner, uid, "mail") if m["category"] == "client")
            valid = incoming(owner, uid, "LC-184 毛重确认 120 kg。", parent=local)
            wrong = incoming(owner, uid, "LC-185 已核对件数。", at="12:02", parent=local)
            conflict = incoming(owner, uid, "LC-184 请复核毛重 242 kg。", at="12:05", parent=parent)
            docs = {d["id"]: d for d in read(owner, uid, "mail")}
            self.assertEqual(docs[valid]["reply_to"], local)
            self.assertFalse(docs[valid]["thread_notice"])
            self.assertIn("客户原话", docs[wrong]["thread_notice"])
            self.assertEqual(docs[conflict]["reply_to"], parent)
            self.assertIn("回复", docs[conflict]["thread_notice"])
            self.assertNotIn(str(other), str(docs[conflict]))
            self.assertEqual(before, row(owner, other))
            return conflict, parent

        source, parent = self.db(prepare)
        self.login("lin")
        self.p.locator(".record").filter(has_text="LC-184").click()
        self.button("客户原件")
        current = self.p.locator(".original")
        expect(current).to_have_attribute("data-origin", source)
        expect(current).to_contain_text(parent)
        expect(current).to_contain_text("关联待核")
        self.shot("client-reply-review")
        self.button("逐项核实")
        expect(self.p.locator("dialog")).to_contain_text("关联待核")

    def test_customer_delivery_follow_up_on_phone(self):
        def prepare():
            uid, _ = offered(self.people)
            clock("13:00", advance=True)
            incoming(self.people["lin"], uid, "LC-184 不含清关，目的地请送仓。")
            self.assertFalse(any(d["eligible"] for d in read(self.people["zhou"], uid, "compare")))

        self.db(prepare)
        p = self.new_page(390, 844)
        self.login("lin", p)
        p.locator(".record").filter(has_text="LC-184").click()
        for phrase in ("林悦", "送仓地址", "交付条件", "不能使用原回价"):
            expect(p.locator(".hold")).to_contain_text(phrase)
        self.shot("client-delivery-review", p)
