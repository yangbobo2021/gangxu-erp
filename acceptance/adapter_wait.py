# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Optional Agent SDK probes. No real endpoint, credentials or sleeping."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
from django.test import SimpleTestCase

from assistant.deep import Deep
from infrastructure.mail_agent import BatchLedger
from infrastructure.standard import MODEL, Standard
from modules.inquiry.api import extraction


class Waiting(SimpleTestCase):
    def attempt(self, failure=None):
        with TemporaryDirectory() as temp:
            key = Path(temp) / "fake"
            key.write_text("offline-fixture")
            log = Path(temp) / "calls"
            log.write_text('{"authorized":"synthetic-only","max_calls":10,"max_fen":1000}\n')
            for file in (key, log):
                file.chmod(0o600)
            ledger = BatchLedger(log)
            ledger.ref = dict(team="T", member=1, run="new", work="sample")
            ledger.scope = lambda: True
            ledger.tool = "extract_source"
            sdk = Deep(Standard(key, ledger, lambda name, _: name == ledger.tool, "offline"))
            args = {"items": [{"field": "boxes", "source": "body", "value": "18", "quote": "18 箱"}]}
            limits = []

            def handle(request):
                limits.append(request.extensions["timeout"])
                if failure:
                    raise failure("private diagnostic", request=request)
                if limits[0]["read"] < 70:
                    raise httpx.ReadTimeout("reply needs 70 seconds", request=request)
                fn = dict(name=ledger.tool, arguments=json.dumps(args))
                tool = dict(index=0, id="one", type="function", function=fn)
                message = dict(role="assistant", content=None, tool_calls=[tool])
                return httpx.Response(
                    200,
                    request=request,
                    json=dict(
                        id="mock",
                        model=MODEL,
                        object="chat.completion",
                        created=1,
                        usage=dict(prompt_tokens=50, completion_tokens=20, total_tokens=70),
                        choices=[dict(index=0, finish_reason="tool_calls", message=message)],
                    ),
                )

            with patch.object(httpx.HTTPTransport, "handle_request", side_effect=handle):
                if failure:
                    with self.assertRaises(Exception) as error:
                        sdk.propose(extraction(), {"body": "18 箱"})
                    source = error.exception
                    while source.__cause__:
                        source = source.__cause__
                    self.assertIsInstance(source, failure)
                else:
                    self.assertEqual(sdk.propose(extraction(), {"body": "18 箱"}).data, args)
            self.assertEqual(len(limits), 1)
            self.assertNotIn("private diagnostic", str(ledger.usage) + log.read_text())
            self.assertEqual(len(log.read_text().splitlines()), 2 if failure else 3)
            return ledger.usage, limits[0]

    def test_slow_valid_response_is_bounded_and_charged_once(self):
        usage, limits = self.attempt()
        self.assertEqual(usage["tokens"], 70)
        self.assertNotIn("timeout", usage)
        self.assertTrue(70 <= limits["read"] <= 120)
        for phase in ("connect", "pool", "write"):
            self.assertTrue(0 < limits[phase] <= 15)

    def test_each_timeout_reports_only_its_own_phase_and_limit(self):
        for name in ("read", "write", "connect", "pool"):
            with self.subTest(name):
                usage, limits = self.attempt(getattr(httpx, name.title() + "Timeout"))
                self.assertEqual(usage["billed"], "unknown")
                self.assertNotIn("tokens", usage)
                self.assertEqual(usage["timeout"], {"phase": name, "seconds": limits[name]})

    def test_connection_error_is_not_reported_as_a_timeout(self):
        usage, _ = self.attempt(httpx.ConnectError)
        self.assertEqual(usage["billed"], "unknown")
        self.assertNotIn("timeout", usage)
