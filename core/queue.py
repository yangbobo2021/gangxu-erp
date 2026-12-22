# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Lease a cost-bearing call once. A crashed call stays unknown until explicitly resolved."""

from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from django.db.models import Q

from core.contracts import found, require
from .models import Run, Invocation


def enqueue(a, request, digest, basis):
    pool = Run.objects.filter(team_id=a.team, actor_id=a.id)
    key = request["key"]
    old = pool.filter(Q(key=key) | Q(aliases__contains=[key])).first()
    if old:
        require(old.request_hash == digest and old.role == a.role, "请求号已用于其他任务。")
        return old
    pending = pool.filter(
        role=a.role, request_hash=digest, scope=basis, state__in=("queued", "running")
    ).first()
    if pending:
        require(len(pending.aliases) < 64, "本项正在办理，请从当前进度继续。")
        pending.aliases = [*pending.aliases, key]
        pending.save(update_fields=["aliases"])
        return pending
    return Run.objects.create(
        team_id=a.team,
        actor_id=a.id,
        role=a.role,
        key=request["key"],
        request_hash=digest,
        request=request,
        scope=basis,
        inquiry=request.get("inquiry"),
        intent=request["intent"],
    )


@transaction.atomic
def claim(team=None):
    pool = Run.objects.filter(team_id=team) if team else Run.objects.all()
    pool.filter(
        state__in=("running", "stopping"), started__lt=timezone.now() - timedelta(minutes=3)
    ).update(state="unknown", detail="调用结果未知，不自动重试。请人工核实。", finished=timezone.now())
    job = pool.select_for_update(skip_locked=True).filter(state="queued").order_by("created").first()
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
    if not Run.objects.filter(pk=job.pk, state="running").update(
        state=state, detail=detail, result=result or {}, finished=timezone.now()
    ):
        Run.objects.filter(pk=job.pk, state="stopping").update(
            state="stopped",
            detail="已停止。未采用在途结果，已发请求仍可能计费。",
            finished=timezone.now(),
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


def cancel(a, pk):
    job = found(mine(a).select_for_update().filter(pk=pk).first())
    if job.state == "queued":
        job.state, job.detail, job.finished = "stopped", "领取前已停止，未发出请求。", timezone.now()
    elif job.state == "running":
        job.state, job.detail = "stopping", "已请求停止，不采用返回结果。已发请求仍可能计费。"
    else:
        return job
    job.save(update_fields=["state", "detail", "finished"])
    return job


def live_view(job, window):
    require(
        job.state == "ready" and job.finished and timezone.now() < job.finished + timedelta(minutes=15),
        "展示指令已失效，请按最新依据重新提问。",
    )
    require(job.request.get("window") == (str(window) if window else None), "此提议属于另一窗口。")


def proposed(job, data):
    # Private tool arguments, never trusted as actual effects or returned as raw model text.
    Run.objects.filter(pk=job.pk, state="running").update(proposal=data)
