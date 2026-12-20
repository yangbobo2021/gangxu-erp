# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Exercise the gate on disposable Git repositories, not the developer's branch."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
from unittest import TestCase

from dev import delta, proof, trust


class Engineering(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.run_git("init", "--quiet")
        Path(".gitignore").write_text(".local/\n")
        self.case = Path("acceptance/test_scope.py")
        self.case.parent.mkdir()
        self.case.write_text("class Keep:\n    def test_scope(self): assert True\n")
        self.original = Path("web/static/gx/app.js")
        self.original.parent.mkdir(parents=True)
        self.original.write_text("<h1>登录工作区</h1>")
        self.run_git("add", ".")
        self.run_git(
            "-c",
            "user.name=Tester",
            "-c",
            "user.email=synthetic@example.invalid",
            "commit",
            "--no-gpg-sign",
            "-qm",
            "test: initialize fixture",
        )

    def run_git(self, *args):
        subprocess.run(["git", *args], env=self.env, check=True)

    def test_detect_missing_case_and_actual_write(self):
        self.original.write_text("<h1>欢迎登录港序</h1>")
        self.assertEqual(delta.impact("HEAD")["mode"], "display")
        Path("modules/pricing").mkdir(parents=True)
        Path("modules/pricing/new.py").write_text("def change(): pass")
        scope = delta.impact("HEAD")
        self.assertEqual(scope["mode"], "full")
        self.assertIn("pricing", scope["modules"])
        self.run_git("mv", str(self.case), "acceptance/removed.py")
        self.assertTrue({str(self.case), "acceptance/removed.py"} <= set(delta.impact("HEAD")["paths"]))
        with self.assertRaises(SystemExit):
            trust.enforce("HEAD")
        with self.assertRaises(SystemExit):
            trust.expected([])

    def test_incomplete_collection_invalidates_proof(self):
        area = proof.path()
        area.mkdir(parents=True)
        scope = delta.impact("HEAD")
        need = trust.expected([])
        test = area / "tests.json"
        report = {"collected": need, "started": need, "passed": []}
        test.write_text(json.dumps(report))
        (area / "run.log").write_text("test")
        stamp = area / "proof.json"
        proof.attest(scope, area, "通过")
        self.assertEqual(proof.inspect(stamp, scope)[0], "未验证")
        test.write_text(json.dumps(report | {"passed": need}))
        proof.attest(scope, area, "通过")
        self.assertEqual(proof.inspect(stamp, scope)[0], "通过")
        test.unlink()
        self.assertEqual(proof.inspect(stamp, scope)[0], "未验证")
