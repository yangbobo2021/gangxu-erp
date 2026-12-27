# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Run both required groups locally, or just the independent UI group on CI."""

import argparse
import json
import os
from pathlib import Path
import subprocess

from dev import delta, proof, trust

# The first split is anchored to the reviewed snapshot, not to whatever is present now.
# Keep these six files intact. Put new cases in another ux_*.py file.
ORIGINALS = (
    "choice_context",
    "duty_decisions",
    "followthrough",
    "proof_decision",
    "work_decisions",
    "work_layout",
)
FILE_SET = "a2cdb5bf581cff06496b1850eadc901312f094d12c63aa9756900ad5431a7b16"
CASE_SET = "7a96c5b1fdac7ce4f0fc7ff9d2cf1f11861a20ef283960880610dfe7e3ba89ef"


def fingerprint(lines):
    return delta.digest(("\n".join(sorted(lines)) + "\n").encode())


def plan():
    originals = ["acceptance.ux_" + name for name in ORIGINALS]
    files = [Path(label.replace(".", "/") + ".py") for label in originals]
    if any(not p.is_file() or p.is_symlink() for p in files):
        raise SystemExit("缺少已验界面文件或文件被替换")
    if fingerprint(f"{delta.digest(p.read_bytes())}  {p.as_posix()}" for p in files) != FILE_SET:
        raise SystemExit("界面原题发生变化")
    if fingerprint(trust.expected(originals)) != CASE_SET:
        raise SystemExit("界面用例清单与独立记录不符")
    labels = sorted("acceptance." + p.stem for p in Path("acceptance").glob("ux_*.py"))
    cases = trust.expected(labels)
    if {c.rsplit(".", 2)[0] for c in cases} != set(labels) or set(cases) & set(trust.expected([])):
        raise SystemExit("验收模块缺失或重复")
    return labels, cases


def confirm(cases, report):
    if (report["skipped"], report["errors"], report["failures"]) != ([], 0, 0):
        raise SystemExit("界面检查存在跳过、错误或失败")
    trust.compare(cases, report)


def run_core(info):
    previous = set(proof.ROOT.glob("*"))
    subprocess.run(["./gx", "check", "--base", info["base"]], check=True)
    created = set(proof.ROOT.glob("*")) - previous
    if len(created) != 1:
        raise SystemExit("缺少本次唯一的基础组记录")
    receipt = created.pop() / "proof.json"
    info.update(core=str(receipt), core_digest=delta.digest(receipt.read_bytes()))


def check_core(info):
    receipt = Path(info["core"])
    raw = receipt.read_bytes()
    saved = json.loads(raw)
    if (
        delta.digest(raw) != info["core_digest"]
        or saved["mode"] != "full"
        or saved["base"] != info["base"]
        or proof.inspect(receipt, info)[0] != "通过"
    ):
        raise SystemExit("基础组与本次版本或证据不一致")
    confirm(trust.expected([]), json.loads(receipt.with_name("tests.json").read_text()))


def run(base, ux_only):
    info = delta.changes(trust.sha(base))
    trust.enforce(info["base"])
    labels, cases = plan()
    area = Path(".local/ux-proofs") / proof.path().name
    area.mkdir(mode=0o700, parents=True)
    report = area / "tests.json"
    cmd = ["./gx", "test", *labels]
    info.update(mode="ux", labels=labels, started=proof.now(), commands=[cmd])
    try:
        if not ux_only:
            run_core(info)
        print("界面检查", info["head"], len(cases), fingerprint(cases), flush=True)
        env = os.environ.copy() | {"GX_COLLECTION": str(report.resolve())}
        with (area / "run.log").open("w") as log:
            with subprocess.Popen(
                cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
            ) as process:
                for line in process.stdout:
                    log.write(line)
                    print(line, end="", flush=True)
                if process.wait():
                    raise SystemExit("界面检查失败")
        if any(
            p.is_symlink() or not p.is_file() or not p.stat().st_size for p in (area / "run.log", report)
        ):
            raise SystemExit("缺少本次界面执行证据")
        confirm(cases, json.loads(report.read_text()))
        if not ux_only:
            check_core(info)
        if plan() != (labels, cases):
            raise SystemExit("执行时界面清单变化")
    except BaseException:
        proof.attest(info, area, "未通过")
        raise
    if proof.attest(info, area, "通过")["result"] != "通过":
        raise SystemExit("版本或工作区在执行期间发生变化")
    if not ux_only:
        print(f"同一工作树完整通过 · 基础 {len(trust.expected([]))} 项 · 界面 {len(cases)} 项")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True)
    parser.add_argument("--ux-only", action="store_true", help="只核界面组，不能代替基础检查")
    args = parser.parse_args()
    run(args.base, args.ux_only)
