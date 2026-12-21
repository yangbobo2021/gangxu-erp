# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Inspect the SDK's final single-value fields and ensure fixed values cannot drift."""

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


class FixedScope(SimpleTestCase):
    def test_role_and_fixed_input_at_http_boundary(self):
        for editing in (False, True):
            with self.subTest(editing=editing):
                transport = Captured()
                current = skill(editable=editing, can_filter=False)
                Deep(transport).propose(current, {"question": "请逐份说明能否核价"})
                (sent,) = transport.calls
                fields = sent["parameters"]["properties"]
                self.assertEqual(set(fields), set(current.schema.model_json_schema()["properties"]))
                self.assertEqual("sale" in fields, editing)
                self.assertEqual("prefill_code" in fields, editing)
                self.assertEqual(fields["row_filter"]["const"], "all")
                self.assertNotIn("anyOf", fields["row_filter"])
                self.assertNotIn("instruction", str(fields["row_filter"]))

    def test_changed_or_lost_constant_never_charged(self):
        current = skill(can_filter=False)
        schema = current.schema.model_json_schema()
        with tempfile.TemporaryDirectory() as tmp:
            key = Path(tmp) / "fake"
            key.write_text("unused-test-fixture")
            key.chmod(0o600)
            ledger = Path(tmp) / "ledger"
            initial = '{"authorized":"synthetic-only","max_calls":10,"max_fen":1000}\n'
            ledger.write_text(initial)
            ledger.chmod(0o600)
            standard = Standard(key, Ledger(ledger), lambda *_: True, "mock")
            for altered in [{"type": "string"}, {"const": "eligible"}]:
                with self.subTest(field=altered):
                    fields = schema["properties"] | {"row_filter": altered}
                    tool = {"name": current.tool, "parameters": schema | {"properties": fields}}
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
                        standard.open(current, {"question": "打开比选"}) as (model, _),
                        patch.object(httpx.HTTPTransport, "handle_request") as transport,
                        self.assertRaises(Unavailable),
                    ):
                        model.http_client.post(BASE + "chat/completions", json=body)
                    transport.assert_not_called()
                    self.assertEqual(ledger.read_text(), initial)
