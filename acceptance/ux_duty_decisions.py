# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""First decisions, return after a real system tick, and registration before handoff."""

from django.test import override_settings
from playwright.sync_api import expect

from dev.scenario import clock
from modules.inquiry.models import Inquiry
from runtime import tracking
from .browser import Browser
from . import three_desk_probe as journey


@override_settings(GX_MR_RATES=True)
class DutyDecisions(Browser):
    prepare = journey.ThreeDesks.prepare

    def test_the_timer_never_replies_or_clears_my_follow_up(self):
        self.db(self.prepare)
        self.login("su")
        p = self.p
        lead = p.locator(".in-next")
        expect(lead).not_to_contain_text("约定复查")
        expect(lead).to_contain_text("不要联系真实客户")
        expect(lead).not_to_contain_text("需要你联系客户")
        self.button("看询问草稿并设提醒")
        note = p.locator("#in-wording")
        expect(p.locator(".in-question")).to_contain_text("不要联系真实客户")
        for text in ("LC-184", "120 kg", "125 kg", "含包装", "何时备齐", "总体积"):
            expect(note).to_contain_text(text)
        expect(note).not_to_contain_text("LC-185")
        at = p.locator("dialog [name=next_check]")
        at.fill("2026-12-24T12:00")
        self.button("预览变化")
        expect(at).to_be_focused()
        expect(p.locator(".in-time-error")).to_contain_text("上海时间")
        at.fill("2026-12-24T12:13")
        self.shot("ask")
        self.confirm()
        expect(lead).to_contain_text("已安排")
        expect(lead).to_contain_text("有新来信")
        expect(lead.locator(".primary")).not_to_have_text("查看询问内容")
        expect(lead).to_contain_text("没有发信")
        p.close()

        def unattended():
            clock("12:13", 24, advance=True)
            tracking.tick("SHA-A")
            self.assertEqual(tracking.tick("SHA-A"), 0)

        self.db(unattended)
        q = self.new_page(1024, 670)
        self.login("su", q)
        expect(q.locator(".in-ticket").first).to_contain_text("现在跟进")
        expect(q.locator(".in-next")).to_contain_text("到时间了")
        expect(q.locator(".in-next h2")).to_contain_text("先刷新")
        expect(q.locator(".in-next .primary").first).to_have_text("刷新收件记录")
        expect(q.locator(".in-times")).to_contain_text("14:10")
        expect(q.locator("#in-receipt")).to_be_empty()
        expect(q.locator("#mail-status")).to_contain_text("可能还有新信")
        expect(q.locator(".in-next")).to_contain_text("上次核对邮箱")
        expect(q.locator(".in-next")).to_contain_text("12:11")
        expect(q.locator(".in-next")).to_contain_text("不能判断客户是否已回复")
        self.shot("due-now", q)
        self.button("记录", q)
        expect(q.locator("dialog")).to_contain_text("系统检查进度")
        expect(q.locator("dialog")).to_contain_text("12:43")
        self.button("关闭", q)
        self.button("我的助理", q)
        expect(q.locator(".duty-item").first).to_contain_text("现在跟进")
        expect(q.locator(".duty-item").first).to_contain_text("12:13")
        expect(q.locator(".duty-item").filter(has_text="LC-184")).to_have_count(1)
        self.assertNotIn("手办", q.locator("#work-results").inner_text())
        expect(q.locator("#work-results [data-mail-warning]")).to_be_in_viewport()
        self.assertGreaterEqual(q.locator(".in-choice").bounding_box()["width"], 275)
        self.shot("assistant-clock", q)
        q.locator("details.reading-log summary").click()
        expect(q.locator(".reading-log")).to_contain_text("核实")
        self.assertNotIn("手办", q.locator("#work-results").inner_text())
        expect(q.locator("#work-results")).to_contain_text("上次核对邮箱")
        expect(q.locator("#work-results")).to_contain_text("12:11")
        expect(q.locator("#work-results")).to_contain_text("不能判断客户是否已回复")
        self.shot("assistant-due", q)
        self.button("收起助理", q)
        self.button("安排下次跟进", q)
        q.locator("dialog [name=next_check]").fill("2026-12-24T12:34")
        self.button("预览变化", q)
        expect(q.locator("dialog")).to_contain_text("12:13 改到 12-24 12:34")
        self.button("确认办理", q)
        expect(q.locator(".in-next")).to_contain_text("已安排 12-24 12:34")
        expect(q.locator(".in-times")).to_contain_text("14:10")
        self.assertFalse(self.db(lambda: Inquiry.objects.filter(team_id="SHA-A").exists()))
        self.db(
            lambda: self.box.deliver(
                "12:16", "Re: LC-184", "确认 LC-184 毛重 125 kg，体积 1.3 m³，2026-12-29 09:00 货好。"
            )
        )
        self.button("刷新", q)
        expect(q.locator("#mail-status")).to_contain_text("已同步")
        expect(q.locator(".in-next")).not_to_contain_text("上次核对邮箱")
        expect(q.locator(".in-next")).to_contain_text("125 kg")
        expect(q.locator(".in-times")).to_contain_text("14:10")
        expect(q.locator("#in-receipt")).to_be_empty()
        expect(q.locator(".in-next")).to_contain_text("原 12-24 12:34 跟进提醒已结束")
        expect(q.locator(".in-next")).not_to_contain_text("原 12-24 12:13")
        self.shot("after-new-mail", q)
        self.button("记录", q)
        expect(q.locator("dialog")).to_contain_text("收到新来件")
        self.shot("superseded-reminder", q)

    def test_exclude_only_the_attachment_not_the_identical_value_in_the_follow_up(self):
        self.db(self.prepare)
        self.db(
            lambda: self.box.deliver(
                "12:12", "Re: LC-184", "确认 LC-184 毛重 125 kg，体积 1.3 m³，2026-12-29 09:00 货好。"
            )
        )
        self.login("su")
        p = self.p
        self.button("核对登记内容")
        p.set_viewport_size({"width": 320, "height": 725})
        choice = p.get_by_role("button", name="排除 01 附件的 125 kg")
        choice.scroll_into_view_if_needed()
        expect(choice).to_be_in_viewport(ratio=1.0)
        self.assertTrue(p.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        expect(p.locator(".in-diff")).to_contain_text("不用先退回")
        expect(p.locator(".in-diff")).to_contain_text("不会退信")
        self.shot("two-125")
        self.button("排除 01 附件的 125 kg")
        dialog = p.locator("dialog")
        expect(dialog).to_contain_text("01 附件")
        expect(dialog).to_contain_text("其他来源")
        dialog.get_by_label("办理依据").fill("以客户补件为准，本次不使用首封附件")
        self.button("预览变化")
        expect(dialog).to_contain_text("只排除")
        expect(dialog).to_contain_text("01 附件")
        self.shot("one-source-out")
        self.button("确认办理")
        expect(p.locator("#in-receipt")).to_contain_text("回执")
        self.button("核对登记内容")
        remaining = p.get_by_role("button", name="排除 02 正文的 125 kg")
        expect(remaining).to_be_visible()
        expect(p.locator(".in-diff")).to_contain_text("已排除")
        expect(p.get_by_label("毛重", exact=True)).to_have_value("125")
        self.shot("second-source-kept")
        # The first tap must be safe before any timed notice has had time to fade.
        controls = p.locator(".in-bottom button")
        expect(controls).to_have_count(2)
        for control in controls.all():
            expect(control).to_be_in_viewport(ratio=1)
            self.assertFalse(
                control.evaluate("""el => {
                    const a = el.getBoundingClientRect();
                    const b = document.querySelector("#notice").getBoundingClientRect();
                    return a.top < b.bottom && a.bottom > b.top && a.left < b.right && a.right > b.left;
                }""")
            )
        self.assertFalse(self.db(lambda: Inquiry.objects.filter(team_id="SHA-A").exists()))

    def test_all_eight_fields_visible_and_independent_from_permission_to_reuse(self):
        self.db(self.prepare)
        self.db(
            lambda: self.box.deliver(
                "12:12", "Re: LC-184", "确认 LC-184 毛重 125 kg，体积 1.3 m³，2026-12-29 09:00 货好。"
            )
        )
        p = self.p
        p.set_viewport_size({"width": 390, "height": 720})
        self.login("su")
        p.locator(".in-ticket").filter(has_text="LC-184").click()
        self.button("核对登记内容")
        self.button("从原文选择品名")
        self.button("直达优先")
        expect(p.get_by_label("品名", exact=True)).to_have_value("直达优先")
        expect(p.get_by_label("采用品名")).not_to_be_checked()
        for name, phrase in [("品名", "纸质笔记本"), ("客户要求", "直达优先")]:
            self.button("从原文选择" + name)
            self.assertNotIn("125 kg", "".join(p.locator("dialog button").all_inner_texts()))
            if name == "客户要求":
                expect(p.locator("dialog")).to_contain_text("已填作品名")
            self.button(phrase)
            expect(p.get_by_label("采用" + name)).not_to_be_checked()
        expect(p.locator(".in-bulk-scope")).to_contain_text("8 项")
        expect(p.locator(".in-bulk-scope")).to_contain_text("逐项核实")
        self.button("选用有值项")
        expect(p.locator(".in-progress-row")).to_contain_text("核价可用 0 项")
        service = p.get_by_label("服务范围", exact=True)
        service.fill("机场到仓库")
        self.button("预览登记")
        expect(p.locator(".field-error")).to_contain_text("依据")
        self.button("按选中的原件填写")
        note = p.get_by_label("核对依据", exact=True)
        self.assertIn("02 正文", note.input_value())
        self.assertIn("01 正文", note.input_value())
        self.assertIn("120 kg", note.input_value())
        self.assertIn("本次选用 125 kg", note.input_value())
        self.button("预览登记")
        expect(p.locator(".in-inline")).to_contain_text("机场到机场")
        expect(service).to_have_value("机场到仓库")
        self.assertTrue(p.locator("[name=use_volume_cbm]").is_checked())
        service.fill("机场到机场")
        self.button("预览登记")
        preview = p.locator(".in-preview")
        expect(preview.locator(".in-counts")).to_be_in_viewport()
        expect(preview).to_contain_text("登记 8 项")
        expect(preview).to_contain_text("可沿用 0 项")
        expect(preview).to_contain_text("销售还要核对 8 项")
        expect(preview).to_contain_text("机场到机场")
        expect(preview).to_contain_text("未勾选")
        self.shot("none-reused")
        self.button("返回编辑")
        expect(service).to_have_value("机场到机场")
        p.locator("[name=reuse]").check()
        self.button("预览登记")
        expect(preview).to_contain_text("可沿用 7 项")
        expect(preview).to_contain_text("销售还要核对 1 项")
        expect(preview.locator(".in-counts")).to_contain_text("客户要求")
        expect(preview).to_contain_text("直达优先")
        self.shot("seven-reused")
        self.button("确认办理")
        expect(p.locator(".in-times")).to_contain_text("待接 林悦")
        q = self.db(lambda: Inquiry.objects.get(team_id="SHA-A"))
        self.assertEqual(q.owner_id, self.people["su"].pk)
        self.assertEqual(q.service, "机场到机场")
        self.assertEqual(len(q.checks), 7)
        self.assertNotIn("preference", q.checks)
        self.button("记录")
        log = p.locator(".in-mobile-log .in-log")
        expect(log).to_be_visible()
        expect(log).to_contain_text("原文只作本项依据")
        expect(log).to_contain_text("毛重 · 已采用 125 kg")
        expect(log).to_contain_text("01 正文")
        expect(log).to_contain_text("02 正文")
        self.shot("handoff-values-vs-source")
        p.goto(self.live_server_url + f"/inquiries/{q.pk}#history")
        history = p.locator(".timeline")
        expect(history.locator("li")).to_have_count(2)
        expect(history.locator("li").first).to_contain_text("同次提交 · 核价可沿用 7 项")
        expect(history.locator("li").last).to_contain_text("登记本票询价")
        self.shot("one-registration")
        entry = history.locator("li").first
        entry.locator("summary").first.click()
        expect(entry.locator(".event-sources")).to_contain_text("2 份原件")
        expect(entry.locator(".event-sources")).to_contain_text("LC-184")
        expect(entry.locator(".event-sources")).to_contain_text("毛重")
        self.shot("history-mail-names")
        sources = entry.locator(".event-sources").get_by_role("button")
        expect(sources).to_have_count(2)
        sources.filter(has_text="询价 LC-184").click()
        expect(p.locator("article.original > h3")).to_have_text("询价 LC-184")
        expect(p.locator(".doc-nav button").first).to_have_class("chosen")

    def test_excerpt_keeps_the_row_and_the_explicit_check_together(self):
        self.db(self.prepare)
        p = self.p
        p.set_viewport_size({"width": 1366, "height": 768})
        self.login("su")
        self.button("先核对已有资料")
        for key, name, value in (
            ("cargo", "品名", "纸质笔记本"),
            ("preference", "客户要求", "直达优先"),
        ):
            use = p.get_by_label("采用" + name, exact=True)
            action = p.get_by_role("button", name="从原文选择" + name, exact=True)
            action.scroll_into_view_if_needed()
            expect(use).to_be_in_viewport()
            before = use.bounding_box()["y"]
            action.click()
            self.button(value)
            expect(use).not_to_be_checked()
            self.shot("excerpt-return-" + key)
            self.assertAlmostEqual(use.bounding_box()["y"], before, delta=3)
            expect(use).to_be_focused()
            reminder = p.locator('[data-field="' + key + '"]')
            expect(reminder).to_contain_text("核实后勾选")
            p.keyboard.press("Space")
            expect(use).to_be_checked()
            expect(reminder).not_to_contain_text("核实后勾选")
        self.assertEqual(self.db(lambda: Inquiry.objects.filter(team_id="SHA-A").count()), 0)

    def test_a_long_partial_note_never_buries_its_time_or_grants_use(self):
        self.db(self.prepare)
        p = self.p
        p.set_viewport_size({"width": 1366, "height": 768})
        self.login("su")
        self.button("先核对已有资料")
        p.get_by_label("品名", exact=True).fill("纸质笔记本")
        p.locator("[name=reuse]").check()
        note = "确认品名，尚未采用重量。" + "正文和附件仍有差异，等待核实。" * 8
        p.get_by_label("核对依据", exact=True).fill(note)
        self.button("保存部分核对")
        dialog = p.locator("dialog")
        expect(dialog).to_contain_text(note)
        self.shot("before-partial-save")
        granted = dialog.inner_text()
        self.button("确认办理")
        expect(p.locator("#in-receipt")).to_contain_text("回执")
        self.button("记录")
        row = dialog.locator(".in-log section").filter(has_text=note).first
        expect(row).to_be_visible()
        for w in (1366, 320):
            p.set_viewport_size({"width": w, "height": 680})
            time = row.locator(".in-flex small").first
            self.shot("clock-with-reason-" + str(w))
            self.assertTrue(
                time.evaluate("e=>e.offsetHeight<=parseFloat(getComputedStyle(e).lineHeight)+1")
            )
            self.assertFalse(dialog.evaluate("e=>e.scrollWidth>e.clientWidth"))
        self.assertIn("不授权核价", granted)
        self.assertIn("不派发", granted)
        self.assertEqual(self.db(lambda: Inquiry.objects.filter(team_id="SHA-A").count()), 0)
