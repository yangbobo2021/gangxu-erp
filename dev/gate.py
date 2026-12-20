# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Repository checks are deterministic and usable without a Codex session."""

from dev.checks import check
import argparse
import shutil
import subprocess
from pathlib import Path


def run(*args):
    print("+", *args, flush=True)
    result = subprocess.run(args)
    if result.returncode:
        raise SystemExit(result.returncode)


def files():
    raw = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"]
    )
    return [Path(p) for p in raw.decode().split("\0") if p and Path(p).is_file()]


def basics():
    command = ["spex"] if shutil.which("spex") else ["npx", "--yes", "@sublang/spex@6.0.0"]
    run(*command, "lint")
    run("git", "diff", "--check", "HEAD")
    for script in Path("web/static/gx").glob("*.js"):
        with script.open() as source:
            subprocess.run(["node", "--input-type=module", "--check"], stdin=source, check=True)
    check(files())
    for p in files():
        if p.name == "AGENTS.md" or "migrations" in p.parts:
            continue
        if p.suffix in {".py", ".md", ".js", ".css", ".html"} or p.name == "gx":
            start = p.read_text()[:512]
            if start.strip() and "SPDX-FileCopyrightText:" not in start:
                raise SystemExit(f"missing copyright: {p}")


def main(argv):
    mode, *extra = argv or ["status"]
    if mode == "status":
        run("git", "status", "--short", "--branch")
        run("git", "log", "-1", "--format=%H %s")
        print(Path("changes/README.md").read_text())
        return
    if mode in {"context", "impact", "check", "report", "verify"}:
        from dev import proof, delta

        parser = argparse.ArgumentParser(prog="gx " + mode)
        if mode == "context":
            parser.add_argument("query")
            parser.add_argument("--all", action="store_true")
            args = parser.parse_args(extra)
            return delta.index(args.query, None if args.all else 18)
        parser.add_argument("--base")
        args = parser.parse_args(extra)
        if mode == "impact":
            return delta.summary(delta.impact(args.base))
        if mode == "report":
            return proof.report(args.base)
        return proof.verify(args.base, full=mode == "check")
    if mode == "basic":
        if extra:
            raise SystemExit("Use gx test for a subset")
        return basics()
    elif mode not in ("test", "serve", "manage"):
        raise SystemExit(
            "gx status | context | impact | verify | report | basic | check | test [label] | serve [port] | manage <command>"
        )
    run("uv", "sync", "--locked", "--inexact")
    run("uv", "run", "--no-sync", "-m", "dev.isolated", "check" if mode == "test" else mode, *extra)
