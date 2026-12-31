# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Responsibility and timing shared by pre-registration company work."""

from datetime import timedelta

from .access import active, colleague
from .contracts import LEAD, allowed, iso, require
from .models import Job
from .work import Assignment, Refused
from .contracts import Problem


def transition(a, item, event, principal, *, proven=False):
    """Adapt existing jobs and whole-object invitations without a second state store."""
    try:
        current = Assignment(
            item.owner_id,
            item.pending_id,
            getattr(item, "state", "offered"),
            item.due_at if isinstance(item, Job) else None,
        )
        return current.move(event, a.id, principal, a.at, proven=proven)
    except Refused as exc:
        raise Problem(str(exc)) from exc


def set_assignment(job, next_step):
    job.owner_id = next_step.owner
    job.pending_id = next_step.pending
    job.state = next_step.state


def designated(team, role):
    choices = active(team).filter(role=role).order_by("id")
    if choices.count() == 1:
        return choices.first()
    supervisor = active(team).filter(role=LEAD).order_by("id").first()
    require(supervisor, "请先落实具名值班主管。")
    return supervisor


def open_job(a, purpose, owner, arrived, due=None):
    deadline = due or arrived + timedelta(hours=2)
    allowed(owner.team_id == a.team and owner.enabled)
    return Job.objects.create(
        team_id=a.team,
        purpose=purpose,
        owner=owner,
        opened_at=arrived,
        due_at=deadline,
        next_check=min(arrived + timedelta(minutes=30), deadline),
    )


def dispatch(a, job, choice, target=None):
    if choice == "offer":
        allowed(job.owner_id == a.id or a.role == LEAD)
        require(target and target not in (job.owner_id, job.pending_id), "请选择另一位可接手人。")
        job.pending = colleague(a, target)
    else:
        allowed(job.pending_id == a.id)
        if choice == "accept":
            job.owner = job.pending
        job.pending = None


def details(job):
    return {
        "job": str(job.pk),
        "purpose": job.purpose,
        "owner_id": job.owner_id,
        "owner": job.owner.name,
        "pending_id": job.pending_id,
        "pending": job.pending.name if job.pending_id else None,
        "version": job.version,
        "received_at": iso(job.opened_at),
        "due_at": iso(job.due_at),
        "next_check": iso(job.next_check),
        "state": job.state,
        "outcome": job.outcome,
    }
