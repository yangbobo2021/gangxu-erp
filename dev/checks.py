# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Small static guard. Runtime contract and independent write-set tests are still required."""

import ast
from hashlib import sha256
from importlib.util import resolve_name
from pathlib import Path
import re


def references(path, tree):
    package = ".".join(path.parent.parts)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for item in node.names:
                yield node.lineno, item.name
        elif isinstance(node, ast.ImportFrom):
            target = (
                resolve_name("." * node.level + (node.module or ""), package)
                if node.level
                else node.module
            )
            for item in node.names:
                yield node.lineno, f"{target}.{item.name}"
        elif isinstance(node, ast.Call):
            label = ast.unparse(node.func)
            if label.endswith(("import_module", "__import__", "get_model")):
                yield node.lineno, "@dynamic"
            if label.endswith(("ForeignKey", "OneToOneField", "ManyToManyField")):
                args = list(node.args) + [kw.value for kw in node.keywords if kw.arg == "to"]
                if args and isinstance(args[0], ast.Constant) and isinstance(args[0].value, str):
                    yield node.lineno, "@model." + args[0].value


def violations(path, source, owners):
    root, *parts = path.parts
    own = parts[0] if root == "modules" and len(parts) > 1 else root
    errors = []

    def fail(line, detail):
        errors.append(f"{path}:{line} {detail}")

    if "migrations" in path.parts and path.name != "__init__.py":
        expected = Path("core") if own == "core" else Path("modules") / own
        if own not in owners or path.parent != expected / "migrations":
            fail(1, "unowned migration")
    if root not in ("modules", "runtime", "web", "assistant", "core"):
        return errors
    for line, ref in references(path, ast.parse(source, filename=str(path))):
        target, other, *rest = [*ref.split("."), ""]
        bad = False
        if root == "modules" and target == "modules":
            bad = other != own
        if root in ("modules", "core"):
            bad |= target in {
                "assistant",
                "web",
                "runtime",
                "dev",
                "gangxu",
                "deepagents",
                "openai",
                "langchain",
                "infrastructure",
                "acceptance",
                "@dynamic",
            }
            if root == "core":
                bad |= target == "modules"
            if path.stem in ("domain", "rules", "math", "contracts", "agent"):
                bad |= (
                    target == "django"
                    or (target == "core" and other != "contracts")
                    or "models" in ref.split(".")
                )
            if (
                target == "@model"
                and other not in [own, "core", "auth", "settings", "self"]
                and len(rest) > 1
            ):
                bad = True
        if root == "runtime":
            bad = target in ("web", "assistant", "dev", "gangxu", "deepagents", "openai", "@dynamic")
            if target == "modules":
                bad |= other not in owners or not rest or rest[0] != "api"
        if root in ("web", "assistant"):
            bad = target in ("modules", "dev", "@dynamic") or (
                target == "core"
                and other not in ({"contracts", "agent"} if root == "assistant" else {"contracts"})
            )
            if root == "assistant":
                bad |= target in ("web", "django", "subprocess", "os", "infrastructure")
        if bad:
            fail(line, "forbidden dependency " + ref)
    return errors


def check(files):
    owners = {"core"} | {p.parent.name for p in files if p.match("modules/*/models.py")}
    problems = []
    for path in files:
        if path.suffix == ".py":
            problems.extend(violations(path, path.read_text(), owners))
    for line in Path("acceptance/fixtures.sha256").read_text().splitlines():
        digest, _, name = line.partition("  ")
        if (
            not re.fullmatch(r"acceptance/fixtures/[A-Za-z0-9_.-]+", name)
            or sha256(Path(name).read_bytes()).hexdigest() != digest
        ):
            problems.append(f"changed fixture {name}")
    if problems:
        raise SystemExit("\n".join(problems))
    print("boundaries, migration ownership and fixtures: OK", flush=True)
