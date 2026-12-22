# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Independently observe the rows, marks, subject and editable target of a comparison."""

from django.test import TestCase
from playwright.sync_api import expect

from core.contracts import Problem
from core.models import Receipt
from runtime import cowork

from . import test_answer_scope, test_cowork
from .browser import Browser


def proposal(parts, **overrides):
    return {
        "goals": [{"part": f"Q{i}", "tasks": tasks} for i, (_, tasks) in enumerate(parts, 1)],
        "tab": "compare",
        "codes": ["A-71", "B-29"],
        **overrides,
    }


def paired():
    return [
        ("将甲和乙放在一起按时效比较，", ["arrange", "compare"]),
        ("只标出乙。", ["arrange"]),
        ("乙是谁核的？", ["owner"]),
        ("总成本呢？", ["compare"]),
        ("按售价 901.30 美元先为乙预填，", ["prefill"]),
        ("不要保存。", ["no_execution"]),
    ]


class NamedComparison(TestCase):
    setUp = test_cowork.Collaboration.setUp
    ask = test_cowork.Collaboration.ask
    use = test_cowork.Collaboration.use

    def test_distinct_subjects_and_persisted_scope(self):
        parts = paired()
        job, _ = self.ask(
            proposal(parts, prefill_code="B-29", sale="901.30", sort="days"),
            "".join(sentence for sentence, _ in parts),
        )
        self.assertEqual(job["state"], "ready")
        result = job["result"]
        view = result["view"]
        self.assertNotIn("C-03", str(result))
        self.assertEqual(view["layout"]["members"], ["B-29", "A-71"])
        self.assertEqual(view["marked"], [view["working"]["link"]])
        (cost,) = [c for c in result["cards"] if "总成本呢" in c["part"]]
        self.assertIn("627.60", str(cost))
        self.assertNotIn("562.50", str(cost))
        bad = dict(view, layout=dict(view["layout"], members=["A-71", "C-03"]))
        with self.assertRaises(Problem):
            self.use(cowork.land, {"id": job["id"], "observed": bad})
        self.use(cowork.land, {"id": job["id"], "observed": view})
        self.assertEqual(self.use(cowork.resume, {"inquiry": self.uid})["view"], view)
        self.assertEqual(self.before, Receipt.objects.count())

    def test_reject_nested_filter_without_repeating_unknown_values(self):
        parts = [("打开比选，", ["arrange"]), ("只看可核价的回价。", ["arrange"])]
        data = proposal(parts, codes=[])
        data["goals"][1]["untrusted"] = "do-not-echo"
        r, _ = self.ask(data, "".join(t for t, _ in parts))
        self.assertNotIn("result", r)
        self.assertIn("第 2 段含未声明的参数", r["detail"])
        self.assertNotIn("untrusted", str(r))
        self.assertNotIn("do-not-echo", str(r))
        self.assertEqual(self.before, Receipt.objects.count())

    def test_marking_is_not_a_filter(self):
        for i, text in enumerate(
            ("标记甲和乙，所有方案都保留。", "显示全部，突出 A-71 和 B-29。", "仅高亮甲和乙")
        ):
            with self.subTest(text=text):
                parts = [(s, ["arrange"]) for s in text.split("，")]
                job, _ = self.ask(proposal(parts), text, str(i))
                view = job["result"]["view"]
                self.assertFalse(view["layout"].get("members"))
                self.assertEqual(len(view["marked"]), 2)

    def test_separator_does_not_drop_the_second_row(self):
        parts = [("只看甲、", ["arrange"]), ("乙。", ["arrange"])]
        job, _ = self.ask(proposal(parts), "".join(x[0] for x in parts))
        self.assertEqual(job["result"]["view"]["layout"]["members"], ["A-71", "B-29"])

    def test_unseen_mark_does_not_extend_the_group(self):
        parts = [("并排比较 A-71 和 B-29。", ["compare", "arrange"]), ("高亮丙。", ["arrange"])]
        job, _ = self.ask(proposal(parts, codes=["C-03"]), "".join(x[0] for x in parts))
        self.assertNotEqual(job["state"], "ready")
        self.assertEqual(self.before, Receipt.objects.count())

    def test_one_group_and_a_different_unambiguous_edit(self):
        parts = [
            ("并排展示甲和乙。", ["arrange"]),
            ("高亮甲。", ["arrange"]),
            ("先给乙预填 860 美元。", ["prefill"]),
        ]
        job, _ = self.ask(
            proposal(parts, codes=["A-71"], prefill_code="B-29", sale="860"),
            "".join(x[0] for x in parts),
        )
        v = job["result"]["view"]
        self.assertEqual(len(v["marked"]), 1)
        self.assertNotIn(v["working"]["link"], v["marked"])
        self.assertEqual(v["working"]["link"], v["link"])
        self.assertEqual(self.before, Receipt.objects.count())

    def test_explicit_whole_answer_can_differ_from_table(self):
        parts = [("把乙和甲并列展示。", ["arrange"]), ("另核对全部回价的可用性。", ["compare"])]
        job, _ = self.ask(proposal(parts, codes=[]), "".join(x[0] for x in parts))
        self.assertIn("C-03", str(job["result"]["cards"]))
        self.assertEqual(job["result"]["view"]["layout"]["members"], ["A-71", "B-29"])


class PairedBrowser(Browser):
    ask = test_answer_scope.AnswerScope.ask

    def test_actual_table_mark_reopen_and_restore(self):
        turn, result = self.ask(
            "drafts",
            "lin",
            paired(),
            "drafts",
            codes=["A-71", "B-29"],
            panels=["offers", "costs", "terms"],
            columns=["supplier", "code", "cost", "days"],
            sort="days",
            prefill_code="B-29",
            sale="901.30",
        )
        self.assertFalse(result["unanswered"])
        p = self.p
        for action in ("first", "reopen"):
            if action == "reopen":
                p.reload()
            table = p.locator(".offer[data-code]")
            expect(table).to_have_count(2)
            self.assertEqual(table.evaluate_all("els=>els.map(el=>el.dataset.code)"), ["B-29", "A-71"])
            expect(p.locator(".offer[data-marked=yes]")).to_have_count(1)
            expect(p.locator(".offer[data-marked=yes]")).to_have_attribute("data-code", "B-29")
            expect(p.locator(".offer.head span").filter(has_text="供应商")).to_have_count(1)
            expect(p.locator(".writing [name=sale]")).to_have_value("901.30")
        self.button("还原标准比选")
        expect(table).to_have_count(3)
