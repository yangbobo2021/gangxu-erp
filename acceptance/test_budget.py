# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from django.test import SimpleTestCase

from core.agent import Unavailable
from infrastructure.standard import Ledger


class Reservation(SimpleTestCase):
    def test_allowance_survives_concurrent_clients_and_failed_responses(self):
        with TemporaryDirectory() as folder:
            file = Path(folder) / "budget.jsonl"
            file.write_text('{"authorized":"synthetic-only","max_calls":10,"max_fen":1000}\n')
            file.chmod(0o600)

            def reserve(i):
                try:
                    return Ledger(file).reserve(str(i), 2048, "proposal", "synthetic")
                except Unavailable:
                    return None

            with ThreadPoolExecutor(max_workers=4) as threads:
                self.assertEqual(sum(bool(v) for v in threads.map(reserve, range(17))), 10)
            self.assertIsNone(reserve(21))
            self.assertEqual(
                sum(json.loads(line)["hold_fen"] for line in file.read_text().splitlines()[1:]), 900
            )
