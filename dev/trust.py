# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Run this file from the base commit with python -I. No candidate modules imported here."""

import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys

PROTECTED = {
    "gx",
    "dev/gate.py",
    "dev/checks.py",
    "dev/trust.py",
    "dev/runner.py",
    "dev/isolated.py",
    "dev/delta.py",
    "dev/proof.py",
}


def git(*args):
    return subprocess.check_output(["git", *args])


def sha(ref):
    return git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}").decode().strip()


def immutable(name):
    return name in PROTECTED or name.startswith((".github/workflows/", "acceptance/"))


def baseline(base):
    revision = sha(base)
    names = git("ls-tree", "-rz", revision)
    frozen = {}
    for line in names.rstrip(b"\0").split(b"\0"):
        header, path = line.split(b"\t", 1)
        name = path.decode()
        if immutable(name):
            frozen[name] = header.split()[2].decode()
    return frozen


def enforce(base):
    # A new case can be added in its own file. Old material needs a separate reviewed baseline.
    lost = []
    items = baseline(base)
    for name, oid in items.items():
        if "dev/trust.py" not in items and not name.startswith("acceptance/"):
            continue
        p = Path(name)
        if not p.is_file() or p.is_symlink():
            lost.append(name)
            continue
        blob = p.read_bytes()
        if name == "acceptance/fixtures.sha256":
            old = git("cat-file", "blob", oid)
            if set(old.splitlines()) <= set(blob.splitlines()):
                continue
        if hashlib.sha1(b"blob %d\0" % len(blob) + blob).hexdigest() != oid:
            lost.append(name)
    if lost:
        raise SystemExit("基线保护 · 既有检查、材料或预期已改变，需另行复核等效替代\n" + "\n".join(lost))
    print("基线保护 · 已对照", sha(base), flush=True)


def expected(labels):
    cases = []
    for file in sorted(Path("acceptance").rglob("*.py")):
        module = ".".join(file.with_suffix("").parts)
        if not (file.name.startswith("test") or module in labels):
            continue
        tree = ast.parse(file.read_text(), filename=str(file))
        for cls in tree.body:
            if isinstance(cls, ast.ClassDef):
                for fn in cls.body:
                    if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and fn.name.startswith(
                        "test"
                    ):
                        case = f"{module}.{cls.name}.{fn.name}"
                        if not labels or any(case == x or case.startswith(x + ".") for x in labels):
                            cases.append(case)
    if not cases or len(set(cases)) != len(cases):
        raise SystemExit("缺少可收集案例或编号重复")
    return sorted(cases)


def compare(cases, report):
    for key in ["collected", "started", "passed"]:
        observed = sorted(report.get(key, []))
        if observed != cases:
            raise SystemExit(
                f"必验样本不符 {key} 缺失 {set(cases) - set(observed)} 多出 {set(observed) - set(cases)}"
            )
    print("实际收集、执行、通过均为", len(cases), "项", flush=True)


if __name__ == "__main__":
    enforce(sys.argv[1])
    if len(sys.argv) > 2:
        compare(expected(sys.argv[3:]), json.loads(Path(sys.argv[2]).read_text()))
