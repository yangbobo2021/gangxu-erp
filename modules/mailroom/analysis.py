# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Lease a single analysis attempt before I/O. A restart cannot buy another attempt."""

from datetime import timedelta
from uuid import uuid4

from django.utils import timezone

from core.contracts import Change, allowed, iso, require
from .mailbox import box
from .message import digest
from .models import Reading


def pool(a):
    allowed(a.role == "receiver")
    return Reading.objects.filter(document__team_id=a.team).select_related("document")


def _state(r):
    return dict(
        state=r.state,
        started=iso(r.started),
        finished=iso(r.finished),
        detail=r.detail,
        grant=r.grant,
        attempt=r.scope.get("attempt"),
        principal=r.scope.get("principal", {}),
        jobs=r.scope.get("jobs", {}),
        owners=r.scope.get("owners", []),
        items=len(r.result.get("items", [])),
        request=r.usage.get("request"),
    )


def _store(r, before, detail):
    r.version += 1
    r.detail = detail
    r.save()
    return Change("reading", str(r.document_id), r.version, before, _state(r), r.document.sha, detail)


def end(r, state, detail, result=None, usage=None):
    before = _state(r)
    r.state, r.finished = state, timezone.now()
    r.result = result or {}
    r.usage = usage if usage is not None else r.usage
    return _store(r, before, detail)


def expired(a):
    deadline = timezone.now() - timedelta(minutes=3)
    return [
        end(r, "unknown", "执行中断，可能已计费。未重试，请人工核对原件。")
        for r in pool(a).filter(state__in=("running", "stopping"), started__lt=deadline)
    ]


def pending(a):
    return pool(a).filter(state="queued").order_by("document__recorded_at").first()


def intact(r):
    doc = r.document
    return digest(bytes(doc.raw)) == doc.sha and all(
        digest(bytes(part.raw)) == part.sha for part in doc.parts.all()
    )


def lease(a, r, scope):
    b = box(a)
    require(r.state == "queued")
    r.scope = scope
    if scope.get("filed"):
        return end(r, "manual", "旧附件仅留档，未发起重复分析。"), None
    if not b.enabled or not b.model or r.grant != b.version:
        return end(r, "off", "渠道停用或企业许可已变化，未发送给模型，请人工核对原件。"), None
    if not scope["authorised"]:
        detail = (
            "涉及不同主责，不能合并委托。" if len(scope["owners"]) > 1 else "本人委托或发件权限不足。"
        )
        return end(r, "off", detail + "未发送给模型，请人工核对原件。"), None
    if r.document.category != "client" or not intact(r):
        return end(r, "manual", "需复核原件和可用范围。"), None
    active = [x for x in r.locations if x["part"] not in scope.get("historical_parts", ())]
    inputs = {x["key"]: x["text"] for x in active if x["text"]}
    cells = {x["key"]: x["label"] for x in active if "!" in x["label"] and x["part"]}
    if (
        not inputs.get("body")
        or sum(len(x.encode()) for x in [*inputs.values(), *cells.values()]) > 9500
    ):
        return end(r, "manual", "材料长度或类型超出委托范围，请核对完整原件。"), None
    before = _state(r)
    r.state = "running"
    r.started = timezone.now()
    r.scope = scope | {"attempt": uuid4().hex}
    change = _store(r, before, "正在提取原文候选，不会自动登记。")
    return change, dict(
        document=str(r.document_id),
        attempt=r.scope["attempt"],
        principal=scope["principal"],
        work=sorted(scope["jobs"]),
        sha=r.document.sha,
        cells=cells,
        reference=scope["references"][0] if len(scope["references"]) == 1 else "",
        context={
            **({"cells": cells} if cells else {}),
            "sources": inputs,
            "received_at": iso(r.document.received_at),
            "timezone": "Asia/Shanghai",
        },
    )


def current(a, ticket):
    return (
        pool(a)
        .filter(
            document_id=ticket["document"],
            state__in=("running", "stopping"),
            scope__attempt=ticket["attempt"],
        )
        .first()
    )


def live(a, r, scope):
    b = box(a)
    return (
        r.state == "running"
        and scope["authorised"]
        and b.enabled
        and b.model
        and b.version == r.grant
        and intact(r)
        and r.scope == scope | {"attempt": r.scope["attempt"]}
    )


def request_stop(r):
    require(r.state in ("running", "queued"), "这项提取已结束或已停止。")
    if r.state == "queued":
        return end(r, "stopped", "本人已接管，未向模型发出请求。")
    before = _state(r)
    r.state = "stopping"
    return _store(r, before, "已请求停止，不采用返回结果，已发请求仍可能计费。")
