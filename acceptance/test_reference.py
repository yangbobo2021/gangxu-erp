# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""J01. Every write uses the visible preview and confirmation, with an independent database check."""

from hashlib import sha256
import json
import os
from pathlib import Path
from time import monotonic

from playwright.sync_api import expect

from acceptance.browser import Browser
from dev.scenario import FIXTURES, clock, intake
from modules.inquiry.models import Inquiry
from modules.pricing.models import Draft
from core.models import Receipt, Event


class Reference(Browser):
    def register(self, page, second=False):
        self.button("登记询价", page)
        data = self.db(intake)
        if second:
            data.update(
                reference="LC-185",
                received_at=clock("09:25").isoformat(),
                due_at=clock("11:45").isoformat(),
                source="05-LC185.eml",
                boxes=6,
                gross_kg="60",
                volume_cbm="0.48",
                preference="待核",
                ready_at=clock("00:00", 18).isoformat(),
            )
        for name, value in data.items():
            if name in ("route", "service", "to"):
                continue
            page.locator(f'input[name="{name}"]').fill(
                value[:16] if name.endswith("_at") else str(value)
            )
        if not second:
            page.get_by_label("派给").select_option(label="林悦 · 销售")
        self.confirm(page)
        expect(page.locator(".heading h1")).to_have_text(data["reference"])

    def link(self, p, number):
        name = next(FIXTURES.glob(f"{number:02d}-*.eml")).name
        self.button("关联来件", p)
        p.get_by_label("来件", exact=True).select_option(name)
        p.get_by_label("关联原因").fill("核对本票客户参考及上下文")
        self.confirm(p)
        expect(p.locator(".doc-nav .chosen")).to_contain_text(name)
        with p.expect_download() as output:
            p.get_by_text("下载原始邮件", exact=True).click()
        self.assertEqual(
            sha256(output.value.path().read_bytes()).digest(),
            sha256((FIXTURES / name).read_bytes()).digest(),
        )

    def at(self, text):
        self.db(lambda: clock(text, advance=True))

    def within(self, p):
        p.locator(".record").filter(has_text="LC-184").click()
        expect(p.locator(".heading h1")).to_have_text("LC-184")

    def cost(self, buyer, seller, code, amount, profit):
        self.button("采购比选", buyer)
        offer = buyer.locator(f'.offer[data-code="{code}"]')
        offer.click()
        expect(buyer.locator("[data-panel=costs]")).to_contain_text(amount)
        self.button("确认核价", buyer)
        buyer.get_by_label("办理原因").fill("对照报价原件与当前要求")
        self.confirm(buyer)
        expect(offer).to_contain_text("已核价")
        self.button("采购比选", seller)
        seller.locator(f'.offer[data-code="{code}"]').click()
        expect(seller.locator("[data-panel=costs]")).to_contain_text(amount)
        self.button("起草报价", seller)
        seller.locator("[name=sale]").fill("868")
        seller.locator("[name=valid_before]").fill("2026-12-15T16:00")
        seller.get_by_label("办理原因").fill("内部核对报价")
        self.confirm(seller)
        expect(seller.locator(".drafts")).to_contain_text(profit)
        expect(seller.locator(".customer-copy")).not_to_contain_text(amount)
        latest = self.db(
            lambda: (
                Draft.objects.filter(team_id="SHA-A", snapshot__code=code)
                .order_by("-sequence")
                .first()
                .snapshot
            )
        )
        self.assertEqual((latest["code"], latest["cost"], latest["profit"]), (code, amount, profit))

    def save(self, label):
        def rows():
            return {
                "business": list(
                    Receipt.objects.filter(team_id="SHA-A")
                    .order_by("recorded_at")
                    .values("actor__name", "action", "result")
                ),
                "history": list(
                    Event.objects.filter(team_id="SHA-A")
                    .order_by("pk")
                    .values(
                        "object",
                        "kind",
                        "version",
                        "actor_label",
                        "source",
                        "reason",
                        "receipt_id",
                        "before",
                        "after",
                    )
                ),
                "drafts": list(Draft.objects.filter(team_id="SHA-A").values()),
            }

        self.assertEqual(self.db(lambda: Inquiry.objects.values().get(team_id="SHA-B")), self.other)
        self.assertEqual(
            self.db(lambda: Inquiry.objects.values().get(team_id="SHA-A", reference="LC-185")),
            self.neighbor,
        )
        proof = self.db(rows)
        if folder := os.environ.get("GX_SHOTS"):
            Path(folder, "journey-" + label + ".json").write_text(
                json.dumps(proof, ensure_ascii=False, default=str, indent=2)
            )
        return proof

    def observe_t02(self, *pages):
        for page in pages:
            page.evaluate(
                """() => {
                    window.t02={edits:[],clicks:[]}
                    document.addEventListener("change",e=>{
                        if (e.target.matches("input,select,textarea"))
                            window.t02.edits.push(e.target.name || e.target.type)
                    },true)
                    document.addEventListener("click",e=>{
                        const b=e.target.closest("button,a,summary")
                        if(b) window.t02.clicks.push(b.dataset.act || b.type || b.tagName)
                    },true)
                }"""
            )

    def count_t02(self, buyer, seller, elapsed):
        report = {
            "buyer": buyer.evaluate("window.t02"),
            "seller": seller.evaluate("window.t02"),
            "automated_seconds": round(elapsed, 2),
            "human_seconds": None,
        }
        fields, controls = (
            sum(len(report[x][metric]) for x in ("buyer", "seller")) for metric in ("edits", "clicks")
        )
        print("T02 模拟字段变更", fields, "次，按钮与导航", controls, "次，非人工计时")
        if folder := os.environ.get("GX_SHOTS"):
            Path(folder, "t02.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
        self.assertGreater(fields, 0)
        self.assertGreater(controls, 0)

    def test_manual_from_registration_to_corrected_margin(self):
        start = monotonic()
        duty = self.p
        seller = self.new_page(1280, 850)
        buyer = self.new_page(1360, 900)
        self.other = self.db(lambda: Inquiry.objects.values().get(team_id="SHA-B"))
        self.login("su")
        self.register(duty)
        self.button("客户原件", duty)
        for i in [1, 2, 4, 3]:
            self.link(duty, i)
        self.button("全部询价", duty)
        self.register(duty, second=True)
        self.button("客户原件", duty)
        self.link(duty, 5)
        self.neighbor = self.db(
            lambda: Inquiry.objects.values().get(team_id="SHA-A", reference="LC-185")
        )
        self.at("10:35")
        self.login("lin", seller)
        self.within(seller)
        self.button("确认接手", seller)
        seller.get_by_label("办理原因").fill("本人继续处理")
        self.confirm(seller)
        self.button("核实客户与付款方", seller)
        self.button("确认办理", seller)
        expect(seller.locator("#identity-status")).to_have_text("已核实")
        self.button("客户原件", seller)
        seller.locator(".doc-nav button").filter(has_text="01-LC184.eml").click()
        self.button("逐项核实", seller)
        self.button("全部标为采信", seller)
        seller.get_by_label("办理原因").fill("核对首封和附件")
        self.confirm(seller)
        self.at("10:40")
        self.button("询价概览", seller)
        self.button("客户原件", seller)
        self.link(seller, 6)
        self.button("登记历史回复", seller)
        seller.locator("[name=promise_due]").fill("2026-12-14T14:00")
        seller.get_by_label("办理原因").fill("原渠道已有实质答复")
        self.confirm(seller)
        self.button("询价概览", seller)
        expect(seller.locator("main")).to_contain_text("100 分钟")
        self.shot("j01-commitment", seller)
        self.at("11:20")
        self.login("zhou", buyer)
        self.within(buyer)
        self.observe_t02(buyer, seller)
        from_rate = monotonic()
        self.button("客户原件", buyer)
        for j in (7, 8, 9):
            self.link(buyer, j)
        self.cost(buyer, seller, "B-29", "627.60", "240.40")
        self.cost(buyer, seller, "A-71", "562.50", "305.50")
        self.count_t02(buyer, seller, monotonic() - from_rate)
        before = self.save("original")
        self.assertEqual(len(before["drafts"]), 2)
        self.at("11:30")
        self.button("客户原件", seller)
        self.link(seller, 10)
        self.button("内部草稿", buyer)
        expect(buyer.locator(".draft-row")).to_have_count(2)
        expect(buyer.get_by_role("button", name="选用此稿")).to_have_count(0)
        self.shot("j01-expired", buyer)
        self.at("11:40")
        self.button("询价概览", seller)
        self.button("客户原件", seller)
        seller.locator(".doc-nav button").filter(has_text="10-correction").click()
        self.button("逐项核实", seller)
        seller.locator("[name=d_gross_kg]").select_option("accept")
        seller.locator("[name=v_gross_kg]").fill("245")
        seller.locator("[name=resolution]").fill("经客户更正和新版装箱单复核")
        seller.get_by_label("办理原因").fill("更正毛重")
        self.confirm(seller)
        self.cost(buyer, seller, "A-71", "632.50", "235.50")
        self.cost(buyer, seller, "B-29", "706.00", "162.00")
        self.shot("j01-new-margin", seller)
        revised = self.save("amended")
        self.assertEqual(len(revised["drafts"]), 4)
        self.assertTrue(all(old in revised["drafts"] for old in before["drafts"]))
        self.assertEqual({r["actor__name"] for r in revised["business"]}, {"林悦", "苏禾", "周明"})
        self.assertTrue(
            {r["action"] for r in revised["business"]}
            <= {
                "inquiry.register",
                "mail.link",
                "inquiry.accept",
                "party.confirm",
                "inquiry.verify",
                "inquiry.reply",
                "buy.check",
                "draft.save",
            }
        )
        print(
            "同票桌面办理至改重后双草稿",
            round(monotonic() - start, 2),
            "秒，内部回执",
            len(revised["business"]),
        )

        self.at("12:00")
        self.button("客户原件", seller)
        self.link(seller, 11)
        self.button("逐项核实", seller)
        seller.locator("[name=d_preference]").select_option("accept")
        seller.locator("[name=v_preference]").fill("从 PVG 到 FRA 全程禁止中转，不接受中途转运")
        seller.locator("[name=transfer_policy]").select_option("no_transfer")
        seller.locator("[name=resolution]").fill("按客户本批新要求执行")
        seller.get_by_label("办理原因").fill("客户提出硬条件")
        self.confirm(seller)
        self.button("采购比选", buyer)
        for code in ["A-71", "B-29"]:
            offer = buyer.locator(f'.offer[data-code="{code}"]')
            offer.click()
            expect(buyer.locator("[data-panel=costs]")).to_have_attribute("data-code", code)
            expect(buyer.get_by_role("button", name="确认核价", exact=True)).to_have_count(0)
            expect(buyer.get_by_role("button", name="选用方案", exact=True)).to_have_count(0)
        self.shot("j01-hold", buyer)
        self.save("restricted")
        self.at("12:09")
        self.button("客户原件", buyer)
        self.link(buyer, 12)
        self.cost(buyer, seller, "B-29", "706.00", "162.00")
        self.button("内部草稿", buyer)
        expect(buyer.locator(".draft-row")).to_have_count(5)
        self.button("选用此稿", buyer)
        buyer.get_by_label("选用原因").fill("乙对本批全程直飞已补证")
        self.confirm(buyer)
        self.shot("j01-chosen", buyer)
        after = self.save("chosen")
        self.assertEqual(len(after["drafts"]), 5)
        selected = [r for r in after["drafts"] if r["picked_at"]]
        self.assertEqual(len(selected), 1)
        selected = selected[0]["snapshot"]
        self.assertEqual(selected["code"], "B-29")
        self.assertEqual(selected["profit"], "162.00")
        self.assertTrue(selected["transfer_sources"])
        self.assertTrue(all(old in after["drafts"] for old in revised["drafts"]))
        self.assertEqual(after["business"][-1]["action"], "buy.select")
        self.assertEqual(
            [r["action"] for r in after["business"][len(revised["business"]) :]],
            [
                "mail.link",
                "inquiry.verify",
                "mail.link",
                "buy.check",
                "draft.save",
                "buy.select",
            ],
        )
        self.assertEqual(
            self.db(lambda: Inquiry.objects.get(team_id="SHA-A", reference="LC-184").promise_due),
            clock("14:00"),
        )
        print(
            "同一票至内部选用",
            round(monotonic() - start, 2),
            "秒，内部回执",
            len(after["business"]),
        )
