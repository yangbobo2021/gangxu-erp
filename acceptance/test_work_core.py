# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Same public boundaries for a room inspection, with no freight app loaded."""

import ast
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import TestCase

from core.work import Assignment, Bounds, Refused, choose


def imports(source):
    names = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.update(x.name for x in node.names)
        if isinstance(node, ast.ImportFrom):
            names.add("." * node.level + (node.module or ""))
        if isinstance(node, ast.Call) and ast.unparse(node.func).endswith(
            ("__import__", "import_module")
        ):
            names.add("dynamic")
    return names - {"dataclasses", "datetime", "collections.abc"}


class NoDomain(TestCase):
    def test_portable(self):
        src = Path("core/work.py").read_text()
        self.assertFalse(imports(src))
        for bad in ("import modules.inquiry", "from django import db", "import assistant"):
            self.assertTrue(imports(src + "\n" + bad))
        subprocess.run(
            [
                sys.executable,
                "-I",
                "-S",
                "-c",
                """
import sys, runpy
kernel = runpy.run_path("core/work.py")
assert not any(p in sys.modules for p in ("core", "modules", "django", "assistant", "deepagents"))
assert kernel["Bounds"].all("visit", ["east"]).complete(["east"])
""",
            ],
            check=True,
        )

    def test_delivery_and_receipt_do_not_change_requester(self):
        now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        pair = Assignment(11, 22, "offered", now + timedelta(minutes=5))
        self.assertEqual(pair.owner, 11)
        site = Bounds.all("visit", ["west", "east"])
        one = Bounds("visit", frozenset(["east", "west"]), frozenset(), True)
        self.assertTrue(site.permits("visit", "east"))
        self.assertFalse(site.permits("sign", "west"))
        self.assertFalse(site.complete(["west", "west"]))
        self.assertFalse(site.complete(["west", "east", "north"]))
        self.assertFalse(site.complete(["west"]))
        self.assertTrue(one.complete(["west"]))
        self.assertFalse(one.complete(["east", "west"]))
        self.assertFalse(Bounds.all("visit", []).complete([]))
        assigned = pair.move("accept", 22, 11, now)
        self.assertEqual(assigned.owner, 22)
        with self.assertRaises(Refused):
            assigned.move("finish", 22, 11, now, proven=site.complete(["east"]))
        done = assigned.move("finish", 22, 11, now, proven=site.complete(["east", "west"]))
        self.assertEqual((done.owner, done.state), (22, "done"))
        self.assertEqual(assigned.move("release", 22, 33, now).owner, 33)
        self.assertEqual(pair.move("decline", 22, 11, now).owner, 11)
        with self.assertRaises(Refused):
            done.move("finish", 22, 11, now, proven=True)
        with self.assertRaises(Refused):
            pair.move("accept", 22, 11, pair.due)
        with self.assertRaises(Refused):
            pair.move("accept", 33, 11, now)
        with self.assertRaises(Refused):
            pair.move("accept", 22, 11, now, valid=False)
        self.assertEqual(assigned.move("recall", 33, 33, pair.due).owner, 33)
        self.assertEqual(pair.move("accept", 22, 11, now), assigned)

    def test_choice_cannot_extend_authority(self):
        self.assertEqual(choose({1, 2}, preferred={2}), 2)
        self.assertEqual(choose({1, 2}, explicit=1, preferred={2}), 1)
        self.assertIsNone(choose({1}, explicit=2))
        self.assertIsNone(choose({1, 2}, preferred={1, 2}))
        self.assertIsNone(choose({1}, preferred={2}))
        self.assertIsNone(choose({1, 2}, unknown=True, preferred={2}))
