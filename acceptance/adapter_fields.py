# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Optional SDK integration. Inspect the final tool, then exercise the pre-send gate."""

import tempfile
from pathlib import Path
from unittest.mock import patch

import httpx
from django.test import SimpleTestCase

from assistant.deep import Deep
from core.agent import Unavailable
from infrastructure.standard import BASE, MODEL, Ledger, Standard
from runtime.presentation import skill
from .adapter_access import Captured


class Fields(SimpleTestCase):
    def test_tool_parameters_match_the_role_at_the_http_boundary(self):
        for editing in (False, True):
            with self.subTest(editing=editing):
                transport = Captured()
                current = skill(editable=editing)
                Deep(transport).propose(current, {"question": "请逐份说明能否核价"})
                (sent,) = transport.calls
                expected = current.schema.model_json_schema()
                actual = sent["parameters"]
                fields = actual["properties"]
                self.assertEqual(set(fields), set(expected["properties"]))
                self.assertEqual(set(actual["required"]), set(expected["required"]))
                self.assertEqual("sale" in fields, editing)
                self.assertEqual("prefill_code" in fields, editing)
                self.assertIn("instruction", str(fields["row_filter"]))
                self.assertNotIn("scope", fields)

    def test_drift_blocked_before_reserving_or_sending(self):
        current = skill()
        schema = current.schema.model_json_schema()
        fields = schema["properties"]
        old = {name: value for name, value in fields.items() if name != "row_filter"}
        context = {"question": "打开比选"}
        with tempfile.TemporaryDirectory() as tmp:
            key = Path(tmp) / "fake"
            key.write_text("unused-test-fixture")
            key.chmod(0o600)
            ledger = Path(tmp) / "ledger"
            initial = '{"authorized":"synthetic-only","max_calls":10,"max_fen":1000}\n'
            ledger.write_text(initial)
            ledger.chmod(0o600)
            standard = Standard(key, Ledger(ledger), lambda *_: True, "mock")
            for changes in [
                {"properties": old | {"scope": fields["row_filter"]}},
                {"properties": fields | {"sale": {"type": "string"}}},
                {"required": []},
            ]:
                with self.subTest(change=list(changes)):
                    tool = {"name": current.tool, "parameters": schema | changes}
                    body = {
                        "model": MODEL,
                        "max_tokens": 800,
                        "tools": [{"type": "function", "function": tool}],
                        "messages": [
                            {"role": "system", "content": current.instructions},
                            {"role": "user", "content": '{"question":"打开比选"}'},
                        ],
                    }
                    with (
                        standard.open(current, context) as (model, _),
                        patch.object(httpx.HTTPTransport, "handle_request") as transport,
                        self.assertRaises(Unavailable),
                    ):
                        model.http_client.post(BASE + "chat/completions", json=body)
                    transport.assert_not_called()
                    self.assertEqual(ledger.read_text(), initial)
