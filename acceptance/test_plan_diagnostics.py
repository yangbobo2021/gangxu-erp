# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from django.test import TestCase

from acceptance.doubles import Reply
from core.access import principal
from core.models import Receipt
from dev.scenario import seed, act, intake
from runtime import cowork, assistance


class Explanation(TestCase):
    def test_tool_denial_is_not_a_version_change(self):
        su = seed()["su"]
        uid = act(su, "inquiry.register", intake())["object"]
        with principal(su.user) as a:
            state = cowork.resume(a, {"inquiry": uid})
            task = assistance.start(
                a,
                {
                    "key": "example",
                    "intent": "plan",
                    "inquiry": uid,
                    "tab": "summary",
                    "revision": state["revision"],
                    "basis": state["basis"],
                    "question": "打开当前资料",
                },
            )
        old = Receipt.objects.count()
        proposal = Reply(
            {
                "goals": [{"part": "打开当前资料", "tasks": ["open"]}],
                "tab": "compare",
                "codes": ["不存在的编号"],
            }
        )
        assistance.work_once(proposal)
        with principal(su.user) as a:
            info = assistance.progress(a, {"id": task["id"]})
        self.assertEqual(info["state"], "failed")
        self.assertIn("工具未采纳", info["detail"])
        self.assertNotIn("不存在的编号", str(info))
        self.assertEqual(info["invocation"]["core"], "controlled")
        self.assertEqual(Receipt.objects.count(), old)
        self.assertEqual(proposal.calls, 1)
