# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Local receipts are reproducibility aids. GitHub and independent acceptance are separate."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
from uuid import uuid4

from . import delta, trust

ROOT = Path(".local/proofs")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def path():
    return ROOT / (now().replace(":", "-") + "-" + uuid4().hex[:8])


def attest(info, area, outcome):
    current = delta.changes(info["base"])
    unchanged = all(info[k] == current[k] for k in current)
    files = {
        p.name: delta.digest(p.read_bytes())
        for p in area.iterdir()
        if p.is_file() and p.name != "proof.json"
    }
    data = info | {"ended": now(), "result": outcome if unchanged else "未验证", "files": files}
    (area / "proof.json").write_text(json.dumps(data, ensure_ascii=False, indent=2))
    print("记录", area, "·", data["result"])
    return data


def verify(base, full):
    area = path()
    area.mkdir(mode=0o700, parents=True)
    info = delta.impact(base)
    if full and info["mode"] != "full":
        info.update(mode="full", labels=[], checks=info["checks"] + ["主动扩大到全套离线检查"])
    info.update(started=now(), environment="隔离 PostgreSQL · 受控提议和离线模型 · 无渠道")
    delta.summary(info)
    try:
        trust.enforce(info["base"])
        labels = info["labels"]
        cases = trust.expected(labels)
        report = (area / "tests.json").resolve()
        env = os.environ.copy() | {"GX_COLLECTION": str(report)}
        commands = [["./gx", "basic"], ["./gx", "test", *(labels or ["acceptance"])]]
        info["commands"] = commands
        with (area / "run.log").open("wb") as log:
            for cmd in commands:
                with subprocess.Popen(
                    cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
                ) as run:
                    for line in run.stdout:
                        log.write(line)
                        print(line.decode(errors="replace").rstrip(), flush=True)
                if run.returncode:
                    raise SystemExit(run.returncode)
        trust.compare(cases, json.loads(report.read_text()))
    except BaseException:
        attest(info, area, "未通过")
        raise
    data = attest(info, area, "通过")
    if data["result"] != "通过":
        raise SystemExit("运行期间现场变化，请重新验证。")


def inspect(file, tree):
    try:
        saved = json.loads(file.read_text())
        if any(saved[k] != tree[k] for k in ("head", "tree", "dirty")):
            return "未验证", "版本或实际内容已变化"
        if saved["result"] != "通过":
            return saved["result"], "最近一次执行未完成或失败"
        if not {"run.log", "tests.json"} <= saved["files"].keys():
            return "未验证", "缺必要证据"
        for name, checksum in saved["files"].items():
            if Path(name).name != name or delta.digest((file.parent / name).read_bytes()) != checksum:
                return "未验证", "证据内容变化"
        if saved["mode"] == "full":
            labels = []
        elif saved["mode"] == "display" and delta.wording_only(delta.changes(saved["base"])):
            labels = delta.SMOKE
        else:
            return "未验证", "抽验条件已变化"
        if saved["labels"] != labels:
            return "未验证", "少验必要范围"
        observations = json.loads((file.parent / "tests.json").read_text())
        trust.compare(trust.expected(labels), observations)
        return "通过", f"{len(observations['passed'])} 项 · {saved['mode']} · {saved['ended']}"
    except (OSError, ValueError, TypeError, KeyError, SystemExit, subprocess.CalledProcessError):
        return "未验证", "证据缺失、损坏或收集不全"


def report(base):
    current = delta.impact(base)
    print("# 港序 R0 ·", now())
    print(Path("changes/README.md").read_text().splitlines()[3])
    print("\n当前", current["head"], "· 基线", current["base"])
    print("实际工作树", current["tree"], "·", "有未提交修改" if current["dirty"] else "干净")
    print("本次差异", len(current["paths"]), "项。详见 ./gx impact --base", current["base"])
    records = sorted((p for p in ROOT.glob("*") if p.is_dir()), key=lambda p: p.stat().st_mtime_ns)
    if not records:
        print("\n离线检查 · 未验证 · 本副本无记录")
    else:
        latest = records[-1] / "proof.json"
        result, reason = inspect(latest, current)
        print("\n最近一次离线检查 ·", result, "·", reason, "·", latest)
        if current["dirty"]:
            print("仅表示现场自验，合并提交尚待复验。")
    print("集成据实际提交在 GitHub 查 r0-gate。真实模型和独立裁决须另核受控归档。")
    print("复验用 ./gx check。工程自验不能代签 J01 或客户投产。")
