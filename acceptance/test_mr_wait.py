# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Keep a timeout associated with the right attempt, even after a new reservation."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from django.test import SimpleTestCase

from infrastructure.mail_agent import BatchLedger


class TimeoutRecord(SimpleTestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "budget"
        self.path.write_text('{"authorized":"synthetic-only","max_calls":10,"max_fen":1000}\n')
        self.path.chmod(0o600)
        self.ledger = BatchLedger(self.path)
        self.ledger.scope = lambda: True

    def reserve(self, number):
        self.ledger.ref = dict(team="T", member=1, run=number, work="W")
        return self.ledger.reserve("test", 12, "propose_intake", "sample")

    def test_previous_timeout_cannot_leak_or_apply_to_the_next_run(self):
        first = self.reserve(1)
        self.ledger.timed_out(first, "read", 100)
        self.assertEqual(self.ledger.usage["timeout"]["phase"], "read")
        second = self.reserve(2)
        self.ledger.timed_out(first, "read", 100)
        self.ledger.append(dict(type="response", request=first, http=200, tokens=23))
        self.assertEqual(self.ledger.usage, {"request": second, "billed": "unknown"})
        rows = [json.loads(x) for x in self.path.read_text().splitlines()[1:3]]
        self.assertEqual([r["request"] for r in rows], [first, second])
        late = json.loads(self.path.read_text().splitlines()[-1])
        self.assertEqual((late["request"], late["tokens"]), (first, 23))

    def test_no_call_and_known_response_are_not_unknown_charges(self):
        self.ledger.timed_out(None, "pool", 10)
        self.assertEqual(self.ledger.usage, {})
        first = self.reserve(1)
        self.ledger.append(dict(type="response", request=first, http=200, tokens=17))
        self.ledger.timed_out(first, "read", 100)
        self.assertEqual(self.ledger.usage["billed"], "reported")
        self.assertNotIn("timeout", self.ledger.usage)
