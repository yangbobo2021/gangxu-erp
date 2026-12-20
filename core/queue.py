# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Lease a cost-bearing call once. A crashed call stays unknown until explicitly resolved."""

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from core.contracts import found, require
from .models import Run, Invocation


def enqueue(a, request, digest, basis):
    old = Run.objects.filter(team_id=a.team, actor_id=a.id, key=request["key"]).first()
    if old:
        require(old.request_hash == digest and old.role == a.role, "请求号已用于其他任务。")
        return old
    return Run.objects.create(
        team_id=a.team,
        actor_id=a.id,
        role=a.role,
        key=request["key"],
        request_hash=digest,
        request=request,
        scope=basis,
        inquiry=request["inquiry"],
        intent=request["intent"],
    )


@transaction.atomic
def claim():
    Run.objects.filter(state="running", started__lt=timezone.now() - timedelta(minutes=3)).update(
        state="unknown", detail="调用结果未知，不自动重试。请人工核实。"
    )
    job = (
        Run.objects.select_for_update(skip_locked=True)
        .filter(state="queued")
        .order_by("created")
        .first()
    )
    if not job:
        return None
    job.started = timezone.now()
    job.state = "running"
    job.detail = "已领取，正在核实原件及工具权限。"
    job.save(update_fields=["started", "state", "detail"])
    return job


def mine(a):
    return Run.objects.filter(team_id=a.team, actor_id=a.id, role=a.role)


def get(a, pk):
    return found(mine(a).filter(pk=pk).first())


def finish(job, state, detail, result=None):
    Run.objects.filter(pk=job.pk, state="running").update(
        state=state, detail=detail, result=result or {}, finished=timezone.now()
    )


def invoked(job, stats):
    Invocation.objects.update_or_create(run=job, defaults={"usage": stats})


def stats(job):
    return Invocation.objects.filter(run=job).values_list("usage", flat=True).first()


def desk(a, uid):
    from .models import Workspace

    return Workspace.objects.filter(actor_id=a.id, team_id=a.team, role=a.role, inquiry=uid).first()


def save_desk(a, uid, revision, basis, view):
    from .models import Workspace

    current = desk(a, uid)
    require(revision == (current.revision if current else 0), "另一窗口已经修改，请先恢复最新任务。")
    current = current or Workspace(actor_id=a.id, team_id=a.team, role=a.role, inquiry=uid)
    current.view, current.basis, current.revision = view, basis, revision + 1
    current.save()
    return current.revision


def mark(job, result):
    job.landing = result
    job.save(update_fields=["landing"])
    return result
