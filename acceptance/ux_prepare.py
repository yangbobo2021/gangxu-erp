# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Private preparation must be usable in the real form without displacing the person's edits."""

import re
from django.test import override_settings
from playwright.sync_api import expect

from core.access import principal
from core.models import Run, Receipt
from dev.journey import row
from dev.returned import edit, read, returned
from dev.scenario import act, clock
from runtime import assistance, intake, preparation
from .browser import Browser
from .test_work_preparation import Fixed


@override_settings(GX_MR_RATES=True)
class WorkAgent(Browser):
    def setup_desk(self, *, changed=False):
        uid = returned(self.people)
        if changed:
            from .test_work_evidence import revised_weight

            revised_weight(self.people, uid)
        intake.configure("SHA-A", enabled=True, model=True, reason="隔离办公室，虚构内部业务")
        lin = self.people["lin"]
        act(
            lin, "work.delegate", dict(until=clock("14:00", 24), automatic=True, reason="仅核对内部草稿")
        )
        return uid

    def preview_ready(self):
        def start():
            uid = self.setup_desk()
            seller = self.people["lin"]
            with principal(seller.user) as a:
                first = preparation.start(
                    a, dict(inquiry=uid, question=preparation.CHECK_BACK, key="compare-now")
                )
            port = Fixed(
                [
                    dict(intent="inspect", sources=["rate.linked"]),
                    dict(
                        conclusion="verified",
                        citations=["rate.linked"],
                        focus="B-29",
                        alternative="A-71",
                    ),
                ]
            )
            assistance.work_once(port)
            assistance.work_once(port)
            link = next(r["link"] for r in read(seller, "compare", object=uid) if r["code"] == "B-29")
            act(
                seller,
                "draft.save",
                edit(
                    row(seller, uid), "优先时效", link=link, sale="807", valid_before=clock("16:00", 27)
                ),
            )
            return uid, first

        return self.db(start)

    def test_adopt_verified_difference_or_write_personally_and_check_receipt(self):
        uid, first = self.preview_ready()
        self.login("lin")
        p = self.p
        expect(p.locator("[data-prepared]")).to_contain_text("73.50")
        p.locator("[data-prepared] summary").click()
        self.button("核对本次引用的原件")
        originals = p.locator("dialog .decision-original")
        expect(originals).to_have_count(3)
        for rate in ("A-71", "B-29", "C-03"):
            expect(originals.filter(has_text=rate)).to_have_count(1)
        expect(p.locator("dialog")).not_to_contain_text("本批直飞补证相符")
        expect(p.locator("dialog")).not_to_contain_text("LC-185")
        self.button("关闭")
        # The assistant can be slower than opening the send form. Never reset a human edit.
        pending = []
        p.route("**/api/prepared", lambda route: pending.append(route), times=1)
        p.reload()
        p.locator('button[data-choice="send"]').click()
        note = p.get_by_label("给选用人的说明")
        note.fill("先保留这次手写的判断")
        self.assertEqual(len(pending), 1)
        pending[0].continue_()
        expect(p.get_by_role("button", name="填入助理说明")).to_be_visible()
        expect(note).to_have_value("先保留这次手写的判断")
        self.button("填入助理说明")
        note = p.get_by_label("给选用人的说明")
        expect(note).to_have_value(re.compile(".*73.50.*"))
        text = note.input_value()
        note.fill("核实后我有自己的处理意见")
        self.button("预览送选")
        expect(p.locator("dialog")).to_contain_text("自己的处理意见")
        self.assertFalse(self.db(lambda: Receipt.objects.filter(action="draft.submit").exists()))
        p.locator("dialog [data-choice=revise]").click()
        expect(note).to_have_value("核实后我有自己的处理意见")
        note.fill(text)
        self.button("预览送选")
        self.button("确认送选")
        expect(p.locator("dialog")).not_to_be_visible()

        def proof():
            return (
                Run.objects.filter(
                    scope__round=Run.objects.get(pk=first["id"]).scope["round"], scope__step=1
                )
                .get()
                .landing
            )

        landing = self.db(proof)
        self.assertEqual(landing["action"], "draft.submit")
        self.assertEqual(
            self.db(lambda: Receipt.objects.get(action="draft.submit").result["receipt"]),
            landing["receipt"],
        )
        expect(p.locator("[data-prepared]")).to_contain_text(landing["receipt"][:8])
        self.shot("bound-handoff")
        expect(p.locator("[data-tasks] b").first).to_contain_text("进行中", timeout=9000)
        self.button("待办与进度")
        pending = p.locator(".my-list a").filter(has_text="LC-184")
        expect(pending).to_contain_text("等待周明接手")
        expect(pending).to_contain_text("本事项由林悦负责")
        expect(pending).not_to_contain_text("周明 办理中")

    def test_same_letter_stops_old_preview_even_when_board_is_slow(self):
        from .test_resume_decisions import DecisionRecovery

        uid, _ = self.preview_ready()
        self.login("lin")
        p = self.p
        p.locator("button[data-choice=send]").click()
        note = "我已阅读原件，按此前核定的重量准备送选"
        p.get_by_label("给选用人的说明").fill(note)
        self.button("预览送选")
        dialog = p.locator("dialog")
        expect(dialog).to_contain_text(note)
        p.route("**/api/board", lambda route: route.abort())
        self.db(lambda: DecisionRecovery.deliver(self, 256, "12:11"))
        expect(p.locator("#arrival")).to_contain_text("客户补件", timeout=9400)
        expect(dialog.get_by_role("button", name="确认送选")).to_have_count(0)
        expect(dialog).to_contain_text("暂停")
        expect(dialog).to_contain_text(note)
        self.shot("new-source-stops-preview")
        self.button("返回本票")
        expect(p.locator("button[data-choice=send]")).not_to_be_visible()
        expect(p.locator(".decision-status")).not_to_contain_text("2 份当前有效")
        expect(p.locator(".decision-main")).to_contain_text("补件")
        self.assertFalse(self.db(lambda: Receipt.objects.filter(action="draft.submit").exists()))
        self.assertEqual(self.db(lambda: row(self.people["lin"], uid)["gross_kg"]), "245.000")
        p.unroute("**/api/board")
        expect(p.get_by_role("link", name="核对待办补件")).to_be_visible(timeout=9700)

    def test_an_offline_local_price_edit_survives_a_new_customer_letter(self):
        from .test_resume_decisions import DecisionRecovery

        self.preview_ready()
        p = self.p
        p.set_viewport_size({"width": 390, "height": 844})
        self.login("lin")
        self.button("继续调整")
        self.button("调整 A-71 售价")
        p.route("**/api/sync", lambda route: route.abort())
        amount = p.get_by_label("内部售价（USD）")
        why = p.get_by_label("保存理由")
        amount.fill("850.08")
        why.fill("先核实是否接受中转，不送选。")
        expect(p.locator("[data-synced]")).to_contain_text("未同步")
        self.db(lambda: DecisionRecovery.deliver(self, 258, "12:11"))
        expect(p.locator("[data-next]")).to_contain_text("补件", timeout=9500)
        expect(amount).to_have_value("850.08")
        expect(why).to_have_value("先核实是否接受中转，不送选。")
        expect(why).not_to_be_editable()
        with p.expect_popup() as opening:
            p.get_by_role("link", name="保留本页，在新页核对补件").click()
        latest = opening.value
        expect(latest.locator(".in-mails")).to_contain_text("258 kg")
        latest.close()
        expect(why).to_have_value("先核实是否接受中转，不送选。")
        expect(p.get_by_role("button", name="预览保存")).not_to_be_visible()
        expect(p.locator("[data-estimate]")).to_be_empty()
        expect(p.locator("[data-estimate]")).not_to_be_visible()
        expect(p.locator("[data-synced]")).to_contain_text("同步状态未确认，请保留本页")
        self.assertFalse(self.db(lambda: Receipt.objects.filter(action="draft.submit").exists()))
        self.shot("local-change-on-hold")

    def test_preparation_arrival_does_not_move_purchase_invitation(self):
        uid = self.db(lambda: self.setup_desk(changed=True))
        self.login("lin")
        p = self.p
        p.goto(self.live_server_url + f"/inquiries/{uid}#compare")
        target = p.get_by_role("button", name="请同事核价", exact=True)
        expect(target).to_be_visible()
        before = target.bounding_box()["y"]
        p.get_by_label("让助理帮我准备").fill("请查证乙的运价条件")
        self.button("开始准备")
        expect(p.locator("[data-prepared]")).to_contain_text("接管")
        self.assertAlmostEqual(target.bounding_box()["y"], before, delta=2)
        self.assertFalse(self.db(lambda: Receipt.objects.filter(action="draft.submit").exists()))

    def test_human_rewrite_does_not_look_like_a_failed_submission(self):
        self.preview_ready()
        self.login("lin")
        p = self.p
        expect(p.locator("[data-prepared]")).to_contain_text("73.50")
        p.locator('button[data-choice="send"]').click()
        self.button("填入助理说明")
        text = "请按客户直达偏好复核，可用性待确认。"
        note = p.get_by_label("给选用人的说明")
        expect(note).to_have_value(re.compile(".*73.50.*"))
        note.fill(text)
        self.button("预览送选")
        self.button("确认送选")
        expect(p.locator("dialog")).not_to_be_visible()
        for reopen in (False, True):
            if reopen:
                p.reload()
            expect(p.locator(".decision-main")).to_contain_text(text)
            expect(p.locator("[data-prepared]")).to_contain_text("已提交送选，等待周明接手")
            expect(p.locator("[data-prepared]")).not_to_contain_text("未办理")
            p.locator("[data-prepared] summary").click()
            expect(p.get_by_text("当时仅生成建议", exact=False)).to_be_visible()
        self.assertEqual(self.db(lambda: Receipt.objects.filter(action="draft.submit").count()), 1)
        self.assertFalse(
            self.db(lambda: Run.objects.filter(intent="prepare", landing__isnull=False).exists())
        )

    def test_named_investigation_does_not_default_to_all_quotes(self):
        uid = self.db(lambda: self.setup_desk(changed=True))
        self.login("lin")
        p = self.p
        p.goto(self.live_server_url + f"/inquiries/{uid}#compare")
        p.get_by_label("让助理帮我准备").fill("这次只核乙")
        self.button("开始准备")
        expect(p.locator("[data-prepared]")).to_contain_text("接管")

        def propose():
            port = Fixed(
                [
                    dict(intent="inspect", codes=["B-29"], sources=["rate.linked", "rate.conditions"]),
                    dict(conclusion="gap", citations=["rate.linked", "rate.conditions"], focus="B-29"),
                ]
            )
            assistance.work_once(port)
            assistance.work_once(port)

        self.db(propose)
        self.button("核对这次委托")
        scope = p.locator("dialog .target-rates")
        expect(scope.locator("input:checked")).to_have_count(1)
        expect(scope.locator("label").filter(has_text="B-29").locator("input")).to_be_checked()
        expect(p.get_by_label("办理原因", exact=True)).not_to_have_value(re.compile(".*A-71.*"))
        p.get_by_label("请谁核价").select_option(label="周明 · 采购")
        scope.locator("input:checked").uncheck()
        self.button("预览变化")
        expect(p.locator("dialog .error")).to_contain_text("核价范围")
        scope.locator("label").filter(has_text="B-29").locator("input").check()
        self.button("预览变化")
        expect(p.locator("dialog")).to_contain_text("只核对 B-29")
        expect(p.locator("dialog")).not_to_contain_text("A-71")
        self.shot("named-investigation")
        self.button("确认办理")
        expect(p.locator(".handoff")).to_contain_text("只核对 B-29")
        self.assertEqual(self.db(lambda: Receipt.objects.filter(action="buy.request").count()), 3)

    def test_inquiry_page_filters_stops_and_revokes_without_sharing(self):
        uid = self.db(self.setup_desk)
        p = self.p
        p.set_viewport_size(dict(width=390, height=844))
        self.login("lin")
        p.goto(self.live_server_url + f"/inquiries/{uid}#compare")
        field = p.get_by_label("让助理帮我准备")
        field.fill("只看乙")
        self.button("开始准备")
        expect(p.locator("[data-prepared]")).to_contain_text("接管")
        self.db(lambda: assistance.work_once(Fixed([dict(intent="filter", codes=["B-29"])])))
        self.button("应用筛选")
        expect(p.locator(".offer[data-act=rate]")).to_have_count(1)
        expect(p.locator(".offer[data-act=rate]")).to_contain_text("B-29")
        self.shot("filter-only")
        field.fill("先核实交接的条件")
        self.button("开始准备")
        self.button("停止并接管")
        expect(p.locator("[data-prepared]")).to_contain_text("停止")
        self.button("委托设置")
        self.button("撤回内部准备委托")
        self.button("确认撤回")
        expect(field).not_to_be_visible()
        self.assertEqual(
            self.db(lambda: Run.objects.filter(intent="prepare", state="stopped").count()), 1
        )
        self.assertFalse(self.db(lambda: Receipt.objects.filter(action="draft.submit").exists()))

    def test_late_answer_keeps_the_handoff_and_price_controls_still(self):
        uid, _ = self.preview_ready()
        self.login("lin")
        p = self.p
        handoff = p.get_by_role("link", name="查看核价并定价")
        proof = p.get_by_role("button", name="查看核价回执")
        for width, path, locator in [
            (1366, f"/inquiries/{uid}#compare", handoff),
            (1366, f"/decisions/{uid}", proof),
            (390, f"/decisions/{uid}", proof),
            (320, f"/inquiries/{uid}#compare", handoff),
        ]:
            with self.subTest(path=path, width=width):
                p.set_viewport_size(dict(width=width, height=768))
                held = []
                p.route("**/api/prepared", held.append)
                try:
                    with p.expect_request("**/api/prepared"):
                        p.goto(self.live_server_url + path)
                    expect(locator).to_be_visible()
                    before = locator.bounding_box()
                    self.assertTrue(held)
                    for request in held:
                        request.continue_()
                    expect(p.locator("[data-prepared]")).to_contain_text("73.50")
                    after = locator.bounding_box()
                    for coord in ("x", "y"):
                        self.assertAlmostEqual(before[coord], after[coord], delta=1)
                    self.shot(f"ready-{width}-{'proof' if locator is proof else 'handoff'}")
                    p.locator("[data-prepared] summary").click()
                    expect(p.locator("[data-prepared] details")).to_contain_text("Token")
                    if locator is handoff:
                        p.locator(".offer-fields summary").click()
                        expect(p.locator(".offer-fields")).to_contain_text("满足初步计价条件")
                        expect(p.locator(".offer-fields")).to_contain_text("是否直飞请看中转核对")
                finally:
                    p.unroute("**/api/prepared")
        self.assert_clean()
