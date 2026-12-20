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
from . import cowork, presentation
from core.agent import AgentCore, Unavailable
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
    if request["intent"] == "plan":
        return cowork.context(a, request, validate=validate)
    q = inquiry.read(a, request["inquiry"])
    doc = found(next((m for m in mail.rows(a, q["id"]) if m["id"] == request["link"]), None))
    require(doc["category"] == "client", "请指定当前客户来件。")
    basis = {
        "inquiry": q["id"],
        "version": q["version"],
        "source": doc["sha"],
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
    schema = cowork.Ask if body.get("intent") == "plan" else Extract
    request = schema.model_validate(body).model_dump(mode="json")
    require(len(request["key"]) <= 100, "请求标识过长。")
    digest = hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()
    basis, _, _ = context(a, request)
    job = queue.enqueue(a, request, digest, basis)
    return {"id": str(job.id), "state": job.state, "detail": job.detail}


def check(a, job):
    allowed((a.team, a.id, a.role) == (job.team_id, job.actor_id, job.role))
    basis, skill, data = context(a, job.request, validate=job.state in {"queued", "running"})
    require(job.scope == basis)
    return skill, data


def describe(a, job):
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


def work_once(core: AgentCore):
    job = queue.claim()
    if not job:
        return False
    try:
        user = job.actor.user
        with access.principal(user) as a:
            skill, data = check(a, job)
            job.detail = f"已核对版本，正在使用「{skill.label}」。"
            job.save(update_fields=["detail"])
        started = timezone.now()
        answer = core.propose(skill, data)
        queue.invoked(
            job,
            answer.invocation
            | {"tool": skill.tool, "ms": int((timezone.now() - started).total_seconds() * 1000)},
        )
        proposals = skill.schema.model_validate(answer.data)
        with access.principal(user) as a:
            check(a, job)
            try:
                result = (
                    cowork.formulate(a, job, proposals)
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
                queue.finish(job, "failed", "工具未采纳。" + reason + "未自动重试或办理，请手工核实。")
                return True
            message = "已按当前权限核对本票。" if job.intent == "plan" else "已定位候选，仍需逐项核实。"
            queue.finish(job, "ready", message, result)
    except Problem:
        queue.finish(job, "stale", "执行条件已经变化，请重新核对。")
    except ValidationError:
        queue.finish(job, "failed", "模型返回的字段格式与工具要求不符。未自动重试或办理，请手工核实。")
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
