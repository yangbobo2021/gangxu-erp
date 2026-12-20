# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Repository checks are deterministic and usable without a Codex session."""

from dev.checks import check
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
    if mode in ("check", "basic"):
        if extra:
            raise SystemExit("Use gx test for a subset")
        basics()
        if mode == "basic":
            return
    elif mode not in ("test", "serve", "manage"):
        raise SystemExit("gx status | basic | check | test [label] | serve [port] | manage <command>")
    run("uv", "sync", "--locked", "--inexact")
    run("uv", "run", "--no-sync", "-m", "dev.isolated", "check" if mode == "test" else mode, *extra)
