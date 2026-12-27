# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Personal review of live duties and bounded incoming evidence, before registration."""

import hashlib
import json
import re
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from core import queue
from core.agent import Skill
from core.contracts import FOLLOW, Input, SHANGHAI, Text, Version, found, iso, require
from modules.mailroom.api import mailbox
from . import discovery, presentation, tracking


class Target(Input):
    id: UUID
    version: Version


class Ask(Input):
    intent: Literal["work"]
    window: UUID
    key: Text
    question: Text
    scope: Literal["overview", "demand", "inquiries"]
    targets: list[Target] = Field(default_factory=list, max_length=20)
    filter: Literal["all", "late", "mine", "pending"] = "all"
    editor: str = Field(default="", max_length=64)


class Arrival(Input):
    id: UUID
    window: UUID
    observed: dict


Common = Literal[
    "work", "late", "coverage", "date", "today_only", "owner", "next", "limit", "joint", "unsupported"
]
Fields = Literal[Common, "missing"]
Sources = Literal[Fields, "evidence", "changes"]
Single = Literal[Sources, "open", "stay"]


class Goal[T: str](Input):
    part: presentation.PartKey
    tasks: list[T] = Field(min_length=1, max_length=12)


class Plan[T: str](Input):
    goals: list[Goal[T]] = Field(min_length=1, max_length=12)


class LetterPlan(Input):
    locate: Literal["none", "stay"] | presentation.PartKey = Field(
        description="先判定是否要求在页面展示证据。填明确要求展示的那一段编号。只问内容填 none，明确留在原页填 stay。"
    )
    goals: list[Goal[Single]] = Field(min_length=1, max_length=12)

    @model_validator(mode="before")
    @classmethod
    def read_previous(cls, raw, info):
        # A fresh tool call must always make the choice. Older answers had only typed tasks.
        if not (info.context or {}).get("read_answer") or not isinstance(raw, dict) or "locate" in raw:
            return raw
        old = Plan[Single].model_validate(raw)
        tasks = {t for g in old.goals for t in g.tasks}
        if "stay" in tasks:
            choice = "stay"
        elif "open" in tasks:
            choice = next(g.part for g in old.goals if "open" in g.tasks)
        elif "work" in tasks:
            raise ValueError("旧概况答复缺少原件展示判断。")
        else:
            choice = "none"
        return raw | {"locate": choice}


def skill(scope="demand", *, single=True):
    raw = Path(__file__).parent.joinpath("skills/review_work/SKILL.md").read_text()
    # Work lists contain duties, registered records add fields, only intake has the originals.
    sources, _, _ = raw.partition("\n## 单封定位")
    fields, _, _ = sources.partition("\n## 已选来件")
    base, _, _ = fields.partition("\n## 已选业务记录")
    if not len(base) < len(fields) < len(sources) < len(raw):
        raise ValueError("核对工具的适用范围不完整。")
    instructions, schema = {
        "overview": (base, Plan[Common]),
        "inquiries": (fields, Plan[Fields]),
        "demand": (raw, LetterPlan) if single else (sources, Plan[Sources]),
    }[scope]
    return Skill.from_markdown("review_work", "核对本人待办、来件及原文", instructions, schema)


def _read(a, r):
    day = a.at.astimezone(SHANGHAI).date().isoformat()
    ids = [t["id"] for t in r["targets"]]
    require(len(set(ids)) == len(ids))
    target = r["scope"]
    require((target == "overview") == (not ids), "请明确当前核对范围。")
    coverage = {}
    if a.role in FOLLOW and mailbox.configured(a):
        info = mailbox.coverage(a)
        coverage = {
            k: info[k] for k in ("version", "enabled", "current", "received", "total", "gaps", "model")
        }
    if target == "overview":
        items = discovery.query(a, {"topic": "work"})["rows"]
    else:
        topic = "intake" if target == "demand" else "inquiry"
        items = []
        # The initial checkpoint on the letter can be behind an already committed reminder.
        checks = {}
        if a.role in tracking.TOPIC.roles:
            checks = {(w["kind"], w["id"]): w for w in discovery.query(a, {"topic": "work"})["rows"]}
        for t in r["targets"]:
            item = found(
                next(iter(discovery.query(a, {"topic": topic, "object": t["id"]})["rows"]), None)
            )
            require(
                item["id"] == t["id"] and item["version"] == t["version"], "当前勾选已变化，请重新核对。"
            )
            key = (
                ("inquiry", item["inquiry"])
                if item.get("inquiry")
                else ("demand" if target == "demand" else "inquiry", item["id"])
            )
            if check := checks.get(key):
                item.update(
                    {k: check[k] for k in ("due_at", "next_check", "late", "follow_at", "follow_due")}
                )
            elif item.get("next_check"):
                item["next_check"] = None
            items.append(item)
    if r["filter"] != "all":

        def matches(item):
            if r["filter"] == "mine":
                return item["owner_id"] == a.id
            if r["filter"] == "pending":
                return item["pending_id"] == a.id
            return _late(item, a)

        filtered = [it for it in items if matches(it)]
        require(target == "overview" or len(filtered) == len(items), "对象不在本次筛选中。")
        items = filtered
    return {"day": day, "items": items, "coverage": coverage}


def context(a, r):
    facts = _read(a, r)
    # Per-letter work does not depend on another customer's arrivals or the polling heartbeat.
    payload = (
        facts if r["scope"] == "overview" else dict(facts, coverage=facts["coverage"].get("version"))
    )
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    scope = {k: r[k] for k in ("scope", "targets", "filter", "window", "editor")}
    scope.update(team=a.team, actor=a.id, role=a.role, basis=digest, day=facts["day"])
    data = dict(
        role=a.role,
        operator=a.name,
        time=iso(a.at),
        timezone="Asia/Shanghai",
        scope=r["scope"],
        count=len(facts["items"]),
        filter=r["filter"],
        question=r["question"],
        parts=presentation.question_parts(r["question"]),
    )
    return scope, skill(r["scope"], single=len(r["targets"]) == 1), data


def _sources(item):
    draft = item.get("draft", {})
    lines, anchors = [], []
    for field, diff in draft.get("differences", {}).items():
        lines.append(
            draft["labels"][field]
            + ("有冲突，待澄清" if diff["unresolved"] else "有差异，请核对最新原件")
        )
        for val in diff["candidates"]:
            doc = next(m for m in item["materials"] if m["document"] == val["document"])
            loc = next(x for x in doc["locations"] if x["key"] == val["source"])
            lines.append(f"{doc['subject']} · {loc['label']} · {val['quote']}")
            ref = dict(document=val["document"], source=val["source"])
            if ref not in anchors:
                anchors.append(ref)
    if not anchors:
        for doc in reversed(item.get("materials", [])):
            if not doc.get("intact") or doc["status"] in {"detached", "copy", "filed"}:
                continue
            loc = next((x for x in doc["locations"] if x["key"] == "body"), None)
            if loc:
                anchors.append(dict(document=doc["document"], source="body"))
                lines.append(doc["subject"] + " · " + loc["label"] + " · " + loc["text"][:220])
                break
    return lines, anchors


def _missing(item):
    draft = item.get("draft", {})
    labels = draft.get("labels", {})
    names = [labels.get(k, k) for k in draft.get("missing", item.get("missing", []))]
    lines = list(item.get("issues", []))
    if names:
        lines.append("缺项或待裁决 · " + "、".join(names))
    if draft and not item.get("inquiry"):
        lines.append("仍需本人核实原件并确认登记，客户及付款依据另核。")
    return lines or ["当前字段没有已知缺项，仍需按原件复核。"]


def _late(item, a):
    due = tracking.reply_deadline(item)
    return bool(due and due <= iso(a.at))


def _answer(task, item):
    label = item.get("reference") or item.get("purpose", "待核事项")
    who = f"{label} · {item['owner']} 负责"
    if item.get("pending"):
        who += f"，{item['pending']} 待接，接手前主责不变"
    if task == "owner":
        return [who]
    if task == "missing":
        return _missing(item)
    due = tracking.reply_deadline(item)
    timing = f"期限 {due}" if due else "首次已回复，无待履行的答复期限"
    if check := item.get("next_check"):
        timing += f" · 系统下次复查 {check}"
    if follow := item.get("follow_at"):
        state = "请现在跟进" if item["follow_due"] else "待跟进"
        timing += f" · {item['owner']} {follow} {state}，系统检查不代表已联系"
    if task == "date":
        return [f"{label} · {timing}"]
    if task in {"evidence", "changes", "open"}:
        lines, _ = _sources(item)
        if task == "changes" and (q := item.get("current")):
            lines.insert(0, f"正式毛重 {q['gross_kg']} kg · 询价 v{q['version']}，仍需按新原件核实。")
        return lines or [who + f" · {timing}"]
    info = item.get("next_step") or item.get("purpose") or "核对询价"
    return [who + f" · {info} · {timing}" + (" · 已到期" if item.get("late") else "")]


def _location(plan, gaps):
    if not isinstance(plan, LetterPlan) or plan.locate == "stay":
        return None
    marked = {g.part for g in plan.goals if "open" in g.tasks}
    if not marked and plan.locate == "none":
        return None
    basis = next((g for g in plan.goals if g.part == plan.locate), None)
    if (
        not basis
        or marked - {plan.locate}
        or set(basis.tasks) <= {"limit", "stay", "joint", "unsupported"}
    ):
        gaps.append("原件展示的对应问题不明确，已保留当前页面。")
        return None
    return basis.part


def formulate(a, job, plan):
    req = job.request
    facts = _read(a, req)
    items = facts["items"]
    references = {t["reference"].upper() for t in items if t.get("reference")}
    named = {
        x.upper()
        for x in re.findall(
            r"(?<![A-Za-z0-9-])[A-Za-z][A-Za-z0-9]*-\d+(?![A-Za-z0-9-])", req["question"]
        )
    }
    if named:
        require(named <= references, "点名对象与当前范围不一致，请重新选择。")
        items = [t for t in items if t.get("reference", "").upper() in named]
    parsed, gaps = presentation.bind_goals(req["question"], plan)
    locate = _location(plan, gaps)
    cards = []
    target = None
    requested = {k for goal in parsed.goals for k in goal.tasks}
    if isinstance(plan, LetterPlan) and plan.locate == "stay":
        requested.add("stay")
    # A missing clause may qualify any instruction. A separate, unsupported request
    # still gets a gap, but cannot cancel an independently requested read-only focus.
    hold_view = bool(gaps or requested & {"joint", "stay"}) or any(
        "unsupported" in g.tasks and len(set(g.tasks)) > 1 for g in parsed.goals
    )
    if req["scope"] == "overview" and requested & {"work", "late", "next", "owner"}:
        requested.add("coverage")
    for original, g in zip(plan.goals, parsed.goals, strict=True):
        tasks = dict.fromkeys(g.tasks)
        if original.part == locate:
            # The location itself includes the source text. Retain every separate lookup.
            tasks.pop("evidence", None)
            tasks = {"open": None, **tasks}
        for task in tasks:
            lines = []
            if task == "limit":
                lines = ["仅核对与展示，未登记、转交、改价或外发。"]
            elif task == "stay":
                lines = ["保留当前页面，未重新定位。"]
            elif task in {"joint", "unsupported"}:
                gaps.append(
                    "联合办理未开放。" if task == "joint" else f"「{g.part}」不在当前核对能力内。"
                )
                continue
            elif task in {"date", "today_only"}:
                lines = ["当前业务日 " + facts["day"] + " · 上海时间"]
                if task == "date" or len(parsed.goals) > 1 or len(requested) > 1:
                    for item in items:
                        lines.extend(_answer("date", item))
                    if not items:
                        lines.append("当前范围没有可核对的在办期限。")
            elif task == "coverage":
                continue
            elif task in {"evidence", "missing", "changes"} and req["scope"] == "overview":
                gaps.append("请选定待核来件，再展开原文和缺项。")
                continue
            else:
                if task == "open":
                    if req["scope"] == "demand" and len(items) == 1:
                        item = items[0]
                        _, anchors = _sources(item)
                        if anchors:
                            target = dict(
                                id=item["id"],
                                version=item["version"],
                                anchors=anchors,
                                editor=req["editor"],
                            )
                        else:
                            gaps.append("缺少可定位的原件。")
                    else:
                        gaps.append("请指定唯一一份来件再定位，未切换窗口。")
                for item in items:
                    if task != "late" or _late(item, a):
                        lines.extend(_answer(task, item))
                if not lines:
                    lines = [
                        "当前范围内没有已超时的事项。"
                        if task == "late" or req["filter"] == "late"
                        else "在当前授权和筛选范围内没有匹配的在办事项。"
                    ]
            cards.append(dict(part=g.part, kind=task, lines=lines))
    coverage = facts["coverage"]
    if "coverage" in requested:
        if coverage:
            summary = f"邮箱已收 {coverage['received']} / {coverage['total'] if coverage['total'] is not None else '未知'}"
            summary += " · 仍有缺口" if coverage["gaps"] else ""
            if coverage["gaps"] or not coverage["current"]:
                summary += " · 收件可能不全，请核对原邮箱，不能判断客户是否已回复"
            else:
                summary += " · 当前清单"
        else:
            summary = "本人未获授权核对邮箱覆盖。"
        parts = [g.part for g in parsed.goals if "coverage" in g.tasks]
        for part in parts or ["邮箱覆盖"]:
            cards.append(dict(part=part, kind="coverage", lines=[summary]))
    return dict(
        cards=cards,
        gaps=gaps,
        view=None if hold_view else target,
        day=facts["day"],
        effect="read_only",
        total=len(items),
    )


def arrive(a, body):
    p = Arrival.model_validate(body)
    job = queue.get(a, p.id)
    require(job.intent == "work" and job.scope.get("authority") == a.authority)
    queue.live_view(job, p.window)
    require(context(a, job.request)[0] == {k: v for k, v in job.scope.items() if k != "authority"})
    require(job.result["view"] and p.observed == job.result["view"], "当前原件、窗口或编辑不一致。")
    return job.landing or queue.mark(
        job,
        dict(
            effect="view_only", at=iso(a.at), window=str(p.window), id=str(job.pk), observed=p.observed
        ),
    )
