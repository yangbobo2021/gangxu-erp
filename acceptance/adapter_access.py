# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Optional check of the actual SDK's tool schema and historical optional fields. No network."""

import json
from contextlib import contextmanager

import httpx
from django.test import TestCase

from assistant.deep import Deep
from core.access import principal
from core.models import Receipt
from dev.journey import drafted
from dev.scenario import seed
from runtime import assistance, cowork


class Captured:
    def __init__(self):
        self.calls = []

    @contextmanager
    def open(self, skill, context):
        from langchain_openai import ChatOpenAI

        def handle(request):
            (tool,) = json.loads(request.content)["tools"]
            self.calls.append(tool["function"])
            proposal = {
                "goals": [{"part": context["question"], "tasks": ["owner", "compare"]}],
                "tab": "compare",
                "sale": {"unused": "bad"},
                "prefill_code": "unknown",
            }
            call = {
                "id": "one",
                "index": 0,
                "type": "function",
                "function": {"name": skill.tool, "arguments": json.dumps(proposal)},
            }
            return httpx.Response(
                200,
                request=request,
                json={
                    "id": "offline",
                    "model": "fixture",
                    "object": "chat.completion",
                    "created": 1,
                    "choices": [
                        {
                            "index": 0,
                            "finish_reason": "tool_calls",
                            "message": {"role": "assistant", "content": None, "tool_calls": [call]},
                        }
                    ],
                },
            )

        with httpx.Client(transport=httpx.MockTransport(handle), trust_env=False) as client:
            yield (
                ChatOpenAI(
                    model="fixture",
                    api_key="unused-test-fixture",
                    base_url="https://fixture.invalid/v1",
                    http_client=client,
                    http_socket_options=(),
                    max_retries=0,
                    use_responses_api=False,
                ),
                {"model": "fixture", "tokens": 0},
            )


class ScopedTool(TestCase):
    def test_http_contract_and_real_adapter(self):
        people = seed()
        uid, _ = drafted(people)
        before = Receipt.objects.count()
        with principal(people["zhou"].user) as a:
            view = cowork.resume(a, {"inquiry": uid})
            job = assistance.start(
                a,
                {
                    "inquiry": uid,
                    "key": "one",
                    "intent": "plan",
                    "tab": "summary",
                    "question": "谁在跟，哪些报价能用？",
                    "basis": view["basis"],
                    "revision": view["revision"],
                },
            )
        local = Captured()
        self.assertTrue(assistance.work_once(Deep(local)))
        with principal(people["zhou"].user) as a:
            result = assistance.progress(a, {"id": job["id"]})
        self.assertEqual(len(local.calls), 1)
        self.assertEqual(local.calls[0]["name"], "organize_inquiry")
        fields = local.calls[0]["parameters"]["properties"]
        self.assertIn("goals", fields)
        self.assertFalse({"sale", "prefill_code"} & fields.keys())
        self.assertEqual(result["state"], "ready", result["detail"])
        self.assertIn("林悦", str(result["result"]["cards"]))
        self.assertIn("B-29", str(result["result"]["cards"]))
        self.assertIsNone(result["result"]["view"]["working"])
        self.assertEqual(before, Receipt.objects.count())
