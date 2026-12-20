# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""A field is verified only by a named human against one current source."""

from datetime import datetime
from decimal import Decimal
import re
from typing import Literal, get_args
from uuid import UUID

from core.contracts import Edit, Text, When, iso, require
from .sources import observed, sources

Key = Literal["route", "service", "cargo", "boxes", "gross_kg", "volume_cbm", "ready_at", "preference"]
KEYS = get_args(Key)


class Verify(Edit):
    link: UUID
    accept: list[Key]
    reject: list[Key]
    patch: dict[Key, str | int] = {}
    resolution: Text | None = None
    suggestion: UUID | None = None


class Reply(Edit):
    link: UUID
    promise_due: When


def missing(checks):
    return [k for k in KEYS if checks.get(k, {}).get("decision") not in {"accepted", "corrected"}]


def elapsed(q):
    if not q.replied_at:
        return None

    def minutes(start, end):
        return int((end - start).total_seconds() // 60)

    divide = min(q.registered_at, q.replied_at)
    return {
        "before": minutes(q.received_at, divide),
        "after": minutes(divide, q.replied_at),
        "total": minutes(q.received_at, q.replied_at),
    }


def same_reference(q, doc):
    return re.search(r"(?<![A-Za-z0-9_-])" + re.escape(q.reference) + r"(?![A-Za-z0-9_-])", doc["body"])


def decisions(a, q, p, doc, clean):
    require(doc["category"] == "client" and same_reference(q, doc), "请核对本票客户来件。")
    combined = p.accept + p.reject
    require(combined and len(set(combined)) == len(combined), "请选择核实项，同一项只能做一次决定。")
    require(set(p.patch) <= set(p.accept), "更正值需要同时采信。")
    observations = observed(sources(doc))
    checks = q.checks.copy()
    for key in combined:
        accepted = key in p.accept
        updated = key in p.patch
        value = clean[key] if updated else getattr(q, key)
        if accepted and key in ("gross_kg", "boxes", "volume_cbm"):
            candidates = {Decimal(h["value"]) for h in observations if h["field"] == key}
            require(Decimal(value) in candidates, "请提供与确认数值相符的来件或附件。")
            require(len(candidates) == 1 or p.resolution, "正文与附件存在差异，请填写核实依据。")
        if isinstance(value, datetime):
            value = iso(value)
        checks[key] = {
            "decision": ("corrected" if updated else "accepted") if accepted else "rejected",
            "value": str(value) if accepted else None,
            "link": doc["id"],
            "source": doc["sha"],
            "link_version": doc["version"],
            "actor": a.id,
            "at": iso(a.at),
            "suggestion": str(p.suggestion) if p.suggestion else None,
            "resolution": p.resolution,
        }
    return checks
