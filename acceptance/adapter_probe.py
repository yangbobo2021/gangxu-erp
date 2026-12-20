# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Optional suite with the actual Deep Agents SDK and a network-free HTTP transport."""

import json
import tempfile
from pathlib import Path
from unittest.mock import patch

import httpx
from django.test import SimpleTestCase

from assistant.deep import Deep
from infrastructure.standard import MODEL, Ledger, Standard
from modules.inquiry.api import extraction


class IsolatedAdapter(SimpleTestCase):
    def test_sdk_single_tool_http_boundary(self):
        expected = {"items": [{"field": "boxes", "source": "body", "value": "18", "quote": "18 箱"}]}
        calls = []

        def handle(request):
            body = json.loads(request.content)
            calls.append([t["function"]["name"] for t in body["tools"]])
            return httpx.Response(
                200,
                request=request,
                json={
                    "id": "synthetic",
                    "model": MODEL,
                    "object": "chat.completion",
                    "created": 1,
                    "usage": {"prompt_tokens": 55, "completion_tokens": 33, "total_tokens": 88},
                    "choices": [
                        {
                            "index": 0,
                            "finish_reason": "tool_calls",
                            "message": {
                                "role": "assistant",
                                "content": None,
                                "tool_calls": [
                                    {
                                        "index": 0,
                                        "id": "one",
                                        "type": "function",
                                        "function": {
                                            "name": "extract_source",
                                            "arguments": json.dumps(expected),
                                        },
                                    }
                                ],
                            },
                        }
                    ],
                },
            )

        with tempfile.TemporaryDirectory() as tmp:
            key = Path(tmp) / "fake"
            key.write_text("unused-test-fixture")
            key.chmod(0o600)
            file = Path(tmp) / "meter.jsonl"
            file.write_text('{"authorized":"synthetic-only","max_calls":10,"max_fen":1000}\n')
            file.chmod(0o600)
            standard = Standard(key, Ledger(file), lambda name, data: name == "extract_source", "mock")
            with patch.object(httpx.HTTPTransport, "handle_request", side_effect=handle):
                answer = Deep(standard).propose(extraction(), {"body": "18 箱"})
            self.assertEqual(calls, [["extract_source"]])
            self.assertEqual(answer.data, expected)
            self.assertEqual(len(file.read_text().splitlines()), 3)
