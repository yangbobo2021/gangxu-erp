# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Queue a read-only proposal, release the transaction, recheck before disclosing it."""

import hashlib
import json
from typing import Literal
from uuid import UUID

from django.utils import timezone
from pydantic import ValidationError

from core import access, queue
from core.contracts import READ
from . import cowork, presentation, work_review, preparation
from core.agent import AgentCore, RejectedProposal, Unavailable
from core.contracts import FOLLOW, Input, Text, Problem, allowed, found, require, iso
from modules.inquiry import api as inquiry
from modules.mailroom import api as mail


class Extract(Input):
    intent: Literal["extract"]
    inquiry: UUID
    link: UUID
    key: Text


class Poll(Input):
    id: UUID


def discover(a):
    available = {}
    if a.role in FOLLOW:
        skill = inquiry.extraction()
        available["extract"] = {
            "tool": skill.tool,
            "label": skill.label,
            "input": Extract.model_json_schema(),
        }
    if a.role in FOLLOW | {"buy"}:
        work = work_review.skill()
        available["work"] = dict(
            label=work.label, tool=work.tool, input=work_review.Ask.model_json_schema()
        )
    if a.role in READ:
        plan = presentation.skill()
        available["plan"] = {
            "label": plan.label,
            "tool": plan.tool,
            "input": cowork.Ask.model_json_schema(),
        }
    return available


def context(a, request, *, validate=True):
    allowed(request["intent"] in discover(a))
    if request["intent"] == "work":
        return work_review.context(a, request)
    if request["intent"] == "plan":
        return cowork.context(a, request, validate=validate)
    q = inquiry.read(a, request["inquiry"])
    doc = found(next((m for m in mail.rows(a, q["id"]) if m["id"] == request["link"]), None))
    require(doc["category"] == "client", "请指定当前客户来件。")
    basis = {
        "inquiry": q["id"],
        "version": q["version"],
        "source": doc["sha"],
        "channel": mail.mailbox.box(a).version if mail.mailbox.configured(a) else None,
        "link_version": doc["version"],
        "link": doc["id"],
        "owner": q["owner_id"],
        "actor": a.id,
        "role": a.role,
        "team": a.team,
    }
    data = {
        "time": iso(a.at),
        "timezone": "Asia/Shanghai",
        "role": a.role,
        "operator": a.name,
        "team": a.team,
        "sources": inquiry.evidence(doc),
    }
    return basis, inquiry.extraction(), data


def start(a, body):
    schema = {"plan": cowork.Ask, "work": work_review.Ask}.get(body.get("intent"), Extract)
    request = schema.model_validate(body).model_dump(mode="json")
    require(len(request["key"]) <= 100, "请求标识过长。")
    payload = {k: v for k, v in request.items() if k != "key"}
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    basis, _, _ = context(a, request)
    job = queue.enqueue(a, request, digest, basis | {"authority": a.authority})
    return {"id": str(job.id), "state": job.state, "detail": job.detail}


def check(a, job):
    if job.intent == "prepare":
        return preparation.check(a, job)
    allowed((a.team, a.id, a.role) == (job.team_id, job.actor_id, job.role))
    basis, skill, data = context(a, job.request, validate=job.state in {"queued", "running"})
    require(job.scope == (basis | {"authority": a.authority}))
    return skill, data


def describe(a, job):
    if job.intent == "prepare":
        return preparation.progress(a, dict(id=str(job.pk))) | dict(
            intent="prepare",
            created=iso(job.created),
            started=iso(job.started),
            finished=iso(job.finished),
            invocation=queue.stats(job),
        )
    info = {
        "id": str(job.id),
        "state": job.state,
        "intent": job.intent,
        "detail": job.detail,
        "created": iso(job.created),
        "started": iso(job.started),
        "finished": iso(job.finished),
        "invocation": queue.stats(job),
    }
    try:
        check(a, job)
    except Problem:
        return info | {"state": "stale", "detail": "原件、权限或业务版本已变化，请重新核对。"}
    if job.state == "ready":
        info.update(result=job.result, scope=job.scope, landing=job.landing)
    return info


def progress(a, body):
    return describe(a, queue.get(a, Poll.model_validate(body).id))


def stop(a, body):
    return describe(a, queue.cancel(a, Poll.model_validate(body).id))


arrive = work_review.arrive


def activity(a, body):
    Input.model_validate(body)
    records = []
    for job in queue.mine(a).exclude(intent="prepare").order_by("-created")[:32]:
        item = describe(a, job)
        ref = dict(
            inquiry=str(job.inquiry) if job.inquiry else None,
            targets=job.request.get("targets", []),
            window=job.request.get("window"),
        )
        if item["state"] != "stale":
            item.update(ref, question=job.request.get("question", "原件提取"))
        if item["state"] != "ready" or job.intent != "work":
            item.pop("result", None)
        records.append(item)
    automated = []
    if a.role in FOLLOW and mail.mailbox.configured(a):
        from .inbox import rows

        known = set()
        for task in rows(a, None):
            if task["owner_id"] != a.id:
                continue
            for m in task["materials"]:
                r = m["reading"]
                if not r or m["document"] in known:
                    continue
                known.add(m["document"])
                automated.append(
                    dict(
                        id=m["document"],
                        subject=task["id"],
                        reference=task["reference"],
                        state=r["state"],
                        detail=r["detail"],
                        version=r["version"],
                        invocation=r["usage"],
                        authority=r.get("authority"),
                    )
                )
    return {"records": records, "readings": automated}


def format_issue(error):
    # Only known contract labels can reach the user. Never echo a provider error or its input.
    labels = {
        "columns": "比选列",
        "panels": "组件",
        "codes": "回价编号",
        "prefill_code": "预填目标",
        "sort": "排序",
        "scope": "筛选范围",
        "row_filter": "筛选范围",
        "tab": "目标页面",
        "sale": "预填售价",
        "goals": "问题片段",
        "part": "原话",
        "tasks": "任务类型",
        "limit": "办理限制",
        "items": "提取候选",
        "field": "候选字段",
        "source": "原件编号",
        "value": "候选值",
        "quote": "原文引句",
    }
    issues = []
    for item in error.errors(include_url=False, include_input=False):
        name = next((p for p in reversed(item["loc"]) if p in labels), None)
        if item["type"] == "extra_forbidden":
            loc = item["loc"]
            prefix = (
                f"第 {loc[1] + 1} 段"
                if len(loc) > 1 and loc[0] == "goals" and isinstance(loc[1], int)
                else ""
            )
            reason = prefix + "含未声明的参数"
        elif name == "tasks" and item["type"] in {"missing", "too_short"}:
            loc = item["loc"]
            number = f"第 {loc[1] + 1} 段" if len(loc) > 1 and isinstance(loc[1], int) else "片段"
            reason = number + "缺少查询、视图操作或办理限制"
        elif name == "sale":
            reason = "预填售价应为纯数字，最多两位小数"
            if item["type"] == "string_type":
                reason += "，返回类型不符"
        elif name == "columns" and item["type"] == "too_long":
            reason = f"比选最多 {item['ctx']['max_length']} 列"
        else:
            reason = labels.get(name, "参数") + ("缺失" if item["type"] == "missing" else "格式不符")
        if reason not in issues:
            issues.append(reason)
        if len(issues) == 4:
            break
    return (
        "模型返回的字段格式与工具要求不符（" + "、".join(issues) + "）。未自动重试或办理，请手工核实。"
    )


def _live(user, job, external=False):
    with access.principal(user) as a:
        if external and mail.mailbox.configured(a):
            box = mail.mailbox.box(a)
            if not box.enabled or not box.model:
                return False
        current = queue.get(a, job.pk)
        if current.state != "running":
            return False
        check(a, current)
        return True


def work_once(core: AgentCore, transport=None):
    job = queue.claim(team=transport.team if transport else None)
    if not job:
        return False
    try:
        user = job.actor.user
        with access.principal(user) as a:
            skill, data = check(a, job)
            job.detail = f"已核对版本，正在使用「{skill.label}」。"
            job.save(update_fields=["detail"])
        started = timezone.now()

        def record(stats):
            queue.invoked(
                job,
                stats
                | {"tool": skill.tool, "ms": int((timezone.now() - started).total_seconds() * 1000)},
            )

        try:
            if transport is not None:
                transport.authorize(job, skill, data, lambda: _live(user, job, external=True), record)
            require(_live(user, job))
            answer = core.propose(skill, data)
        except RejectedProposal as invalid:
            record(invalid.invocation)
            raise invalid.error from None
        except Exception:
            if transport is not None and transport.ledger.usage.get("request"):
                usage = transport.ledger.usage
                record(usage)
                if usage.get("billed") == "unknown":
                    queue.finish(job, "unknown", "模型响应未知，可能计费，未自动重试。")
                    return True
            raise
        record(transport.ledger.usage | answer.invocation if transport else answer.invocation)
        proposals = skill.schema.model_validate(answer.data, context={"read_answer": True})
        with access.principal(user) as a:
            job = queue.get(a, job.pk)
            if transport:
                require(_live(user, job, external=True))
            if job.state != "running":
                queue.finish(job, "stopped", "已停止。")
                return True
            check(a, job)
            queue.proposed(job, proposals.model_dump(mode="json"))
            try:
                if job.intent == "prepare":
                    preparation.accept(a, job, proposals)
                    return True
                result = (
                    work_review.formulate(a, job, proposals)
                    if job.intent == "work"
                    else cowork.formulate(a, job, proposals)
                    if job.intent == "plan"
                    else inquiry.anchor(proposals, data["sources"])
                )
            except Problem as rejected:
                # Identity and input versions just passed. Never echo a provider value.
                reason = (
                    "当前岗位不能使用提议的字段或入口。"
                    if rejected.status == 403
                    else "提议没有对应当前原话、方案或预填条件。"
                )
                if rejected.code == "rate_reference":
                    reason = "当前回价缺失或简称不唯一，请核对原件并指定完整报价号。"
                queue.finish(job, "failed", "工具未采纳。" + reason + "未自动重试或办理，请手工核实。")
                return True
            message = {
                "plan": "已按当前权限核对本票。",
                "work": "已核对当前范围，未办理正式业务。",
                "extract": "已定位候选，仍需逐项核实。",
            }[job.intent]
            queue.finish(job, "ready", message, result)
    except Problem:
        queue.finish(job, "stale", "执行条件已经变化，请重新核对。")
    except ValidationError as invalid:
        queue.finish(job, "failed", format_issue(invalid))
    except Unavailable as exc:
        queue.finish(job, "failed", str(exc))
    except Exception as exc:
        queue.finish(
            job, "failed", f"助手未返回可用结果（{type(exc).__name__}），没有自动重试。可手工核实。"
        )
    return True


class InquiryJobs(Input):
    inquiry: UUID


def extractions(a, body):
    allowed(a.role in FOLLOW)
    uid = InquiryJobs.model_validate(body).inquiry
    inquiry.read(a, uid)
    records = {}
    for job in queue.mine(a).filter(intent="extract", inquiry=uid).order_by("-created"):
        source = job.scope["link"]
        if source not in records:
            records[source] = describe(a, job)
    return {"records": records}
