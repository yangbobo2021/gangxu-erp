# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Small live index. Git provides both snapshots, AST references are leads only."""

import ast
import hashlib
from pathlib import Path
import re
import json
import subprocess
from .checks import references
from .trust import git, sha

ROOTS = {"web", "runtime", "core", "assistant", "modules", "infrastructure", "gangxu"}
SMOKE = ["acceptance.test_boot", "acceptance.test_handoff_web"]


def files():
    return sorted(
        {
            part.decode()
            for part in git("ls-files", "-z", "--cached", "--others", "--exclude-standard").split(b"\0")
            if part
        }
    )


def default_base():
    try:
        return git("merge-base", "origin/main", "HEAD").decode().strip()
    except subprocess.CalledProcessError:
        raise SystemExit("请指定 --base <工作单的开发前提交>")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def tree():
    data = {}
    for name in files():
        p = Path(name)
        if p.is_symlink():
            raise SystemExit("无法核实符号链接 " + name)
        if p.is_file():
            data[name] = [digest(p.read_bytes()), bool(p.stat().st_mode & 0o111)]
        elif p.exists():
            raise SystemExit("无法核实目录 " + name)
    return data


def changes(base):
    existing = tree()
    changed = git("diff", "--name-only", "-z", "--no-renames", base, "--").decode().split("\0")
    extra = git("ls-files", "--others", "--exclude-standard", "-z").decode().split("\0")
    paths = sorted((set(changed) | set(extra)) - {""})
    head = sha("HEAD")
    return {
        "base": base,
        "head": head,
        "tree": digest(json.dumps(existing, sort_keys=True).encode()),
        "paths": paths,
        "dirty": bool(git("status", "--porcelain", "-z")),
    }


def wording_only(info):
    name = "web/static/gx/app.js"
    paths = [n for n in info["paths"] if not n.startswith("changes/")]
    if paths != [name] or not Path(name).is_file():
        return False
    old = git("show", info["base"] + ":" + name).decode()
    new = Path(name).read_text()
    neutral = r"<h1>(?:欢迎|使用|进入|登录|港序|工作区|[ ·，。]){2,12}</h1>"
    return (
        old != new
        and re.subn(neutral, "", old) == re.subn(neutral, "", new)
        and len(re.findall(neutral, new)) == 1
    )


def impact(base):
    scope = changes(sha(base or default_base()))
    paths = scope["paths"]
    small = wording_only(scope)
    scope.update(
        mode="display" if small else "full",
        checks=["规约和结构", "基线与收集", "展示和登记交接"]
        + ([] if small else ["权限与机构", "实际写入范围", "组合与恢复", "助手契约与页面"]),
        modules=sorted({n.split("/")[1] for n in paths if n.startswith("modules/")}),
        review=[n for n in paths if n.startswith(("acceptance/", "dev/", ".github/"))],
        labels=SMOKE if small else [],
    )
    return scope


def index(query, limit):
    """Surface both entry points and nearby importers. Never execute product code to build the index."""
    tokens = re.findall(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*|[\u4e00-\u9fff]+", query.lower())
    pieces = {
        word
        for token in tokens
        for word in (
            [token] if token.isascii() else [token] + [token[i : i + 2] for i in range(len(token) - 1)]
        )
    }
    hits = []
    for name in files():
        p = Path(name)
        if (
            p.is_symlink()
            or not p.is_file()
            or "migrations" in p.parts
            or p.suffix not in {".py", ".md", ".js"}
        ):
            continue
        if p.parts[0] not in ROOTS | {"specs", "changes", "acceptance"}:
            continue
        content = p.read_text()
        if p.suffix == ".py":
            for n, ref in references(p, ast.parse(content, filename=name)):
                if any(t in ref.lower() for t in tokens):
                    hits.append((5, name, n, "引用 " + ref))
        for n, line in enumerate(content.splitlines(), 1):
            score = sum((5 if word in tokens else 1) for word in pieces if word in line.lower())
            if score:
                hits.append(
                    (
                        score + (1 if p.parts[0] in {"runtime", "modules"} else 0),
                        name,
                        n,
                        line.strip()[:125],
                    )
                )
    ordered = sorted(hits, key=lambda h: (-h[0], h[1], h[2]))
    for _, name, n, line in ordered[:limit]:
        print(f"{name}:{n}  {line}")
    if not ordered:
        print("未命中。回到授权政策、最终动作和相邻验收，不能推断无影响。")
    print(
        f"共 {len(ordered)} 个候选，--all 查看全部。未覆盖运行时隐式依赖、外部资料、生成迁移及保留题。"
    )


def summary(info):
    print(json.dumps(info, ensure_ascii=False, indent=2))
    print("实际差异优先。未声明的业务关系需从最终动作反查。")
