# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Actual SDK, offline provider. R0 paid calls cannot be repeated on a formatting error."""

import json
from contextlib import contextmanager
from unittest.mock import patch
import httpx
from django.test import TestCase

from assistant.deep import Deep
from core.access import principal
from core.models import Invocation, Receipt
from dev.scenario import seed, act, intake
from runtime import assistance, cowork


class LocalProvider:
    def __init__(self):
        self.calls = 0

    @contextmanager
    def open(self, skill, context):
        from langchain_openai import ChatOpenAI

        stats = {}

        def handle(request):
            self.calls += 1
            arguments = {
                "goals": [{"part": context["question"], "tasks": ["compare"]}],
                "columns": ["code", "cost", "days", "supplier", "issues", "transfer", "不能展示的字段"],
            }
            stats.update(request="synthetic-attempt", http=200, model="fixture", tokens=87)
            call = {
                "id": "call1",
                "index": 0,
                "type": "function",
                "function": {"name": skill.tool, "arguments": json.dumps(arguments)},
            }
            return httpx.Response(
                200,
                request=request,
                json={
                    "id": "test",
                    "model": "fixture",
                    "object": "chat.completion",
                    "created": 1,
                    "usage": {"prompt_tokens": 55, "completion_tokens": 32, "total_tokens": 87},
                    "choices": [
                        {
                            "index": 0,
                            "finish_reason": "tool_calls",
                            "message": {"role": "assistant", "content": None, "tool_calls": [call]},
                        }
                    ],
                },
            )

        with (
            httpx.Client(trust_env=False) as client,
            patch.object(httpx.HTTPTransport, "handle_request", side_effect=handle),
        ):
            yield (
                ChatOpenAI(
                    model="fixture",
                    base_url="https://fixture.invalid/v1",
                    api_key="unused-test-fixture",
                    max_retries=0,
                    http_client=client,
                    http_socket_options=(),
                    use_responses_api=False,
                ),
                stats,
            )


class InvalidFormat(TestCase):
    def test_valid_provider_receipt_survives_an_invalid_proposal(self):
        person = seed()["su"]
        uid = act(person, "inquiry.register", intake())["object"]
        with principal(person.user) as a:
            view = cowork.resume(a, {"inquiry": uid})
            job = assistance.start(
                a,
                {
                    "inquiry": uid,
                    "key": "one",
                    "intent": "plan",
                    "question": "哪些方案符合客户要求",
                    "tab": "summary",
                    "basis": view["basis"],
                    "revision": view["revision"],
                },
            )
        before = Receipt.objects.count()
        provider = LocalProvider()
        core = Deep(provider)
        self.assertTrue(assistance.work_once(core))
        self.assertFalse(assistance.work_once(core))
        with principal(person.user) as a:
            result = assistance.progress(a, {"id": job["id"]})
        self.assertEqual(provider.calls, 1)
        self.assertEqual(Receipt.objects.count(), before)
        self.assertEqual(result["state"], "failed")
        self.assertNotIn("不能展示", str(result))
        self.assertEqual(Invocation.objects.count(), 1)
        self.assertEqual(result["invocation"]["request"], "synthetic-attempt")
        self.assertEqual(result["invocation"]["tokens"], 87)
        self.assertEqual(result["invocation"]["tool"], "organize_inquiry")
        self.assertIn("最多 6 列", result["detail"])
