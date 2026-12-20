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
    transfer_policy: Literal["prefer_direct", "no_transfer"] | None = None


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
    return re.search(
        r"(?<![A-Za-z0-9_-])" + re.escape(q.reference) + r"(?![A-Za-z0-9_-]|\s*(?:保持原样|不变))",
        doc["body"],
    )


# A customer amendment is a human decision. Wording checks can block a contradiction,
# but cannot turn an unreviewed sentence into authority to change the inquiry.
_TRANSFER = re.compile(r"中转|转机|转运|换(?:乘|机|飞机|航班)|直达|直飞|经停|联程")
_HARD = re.compile(
    r"(?:禁止|不得|不接受|不能|不可|不准|不许|严禁|不允许|不要|拒绝).{0,6}"
    r"(?:中转|转机|转运|换(?:乘|机|飞机|航班)|经停)|(?:必须|仅限|只限|只接受|务必|只能).{0,4}直[达飞]"
)
_CANCELLED = re.compile(
    r"(?:禁止|不得|不接受)(?:中转|转机|转运)(?:要求|限制)?(?:已|现)?(?:取消|撤回|解除)"
    r"|(?:取消|撤回|解除)(?:禁止|不得|不接受)(?:中转|转机|转运)"
)
_SOFT = re.compile(
    r"直[达飞](?:仍|依然)?优先|优先直[达飞]|(?:接受|可以|可|允许|也能).{0,4}(?:中转|转机|转运|其他方案)|(?:中转|转机|转运).{0,2}(?:可以|可接受)"
)


def changes_transfer(doc, numbers):
    if not numbers:
        return True
    # A numeric correction can also contain a new rule, unlike a reaffirmation.
    return bool(_TRANSFER.search(re.sub(r"直[达飞](?:仍|依然)优先", "", doc["body"])))


def transfer(q, p, doc, clean, docs):
    if "preference" not in p.accept:
        require(not p.transfer_policy, "请同时采信本票客户原话。")
        return {}
    for other in docs:
        if (
            other["category"] == "client"
            and other["id"] != doc["id"]
            and same_reference(q, other)
            and other["received_at"] >= doc["received_at"]
            and changes_transfer(other, observed(sources(other)))
        ):
            require(False, "存在更新或同时到达的客户要求，请先核对原件。")
    body = doc["body"]
    hard = _HARD.search(_CANCELLED.sub("", body))
    soft = _SOFT.search(body)
    pending = any("preference" in hold["fields"] for hold in q.holds)
    # Preserve the existing first-intake review of a stated, non-binding preference.
    if not p.transfer_policy and not pending and "preference" not in p.patch:
        require(
            not hard
            and soft
            and datetime.fromisoformat(doc["received_at"]) == q.received_at
            and _SOFT.search(q.preference),
            "请明确核实中转条件，不能沿用原有偏好。",
        )
        return {"transfer_policy": "prefer_direct", "excerpt": soft[0]}
    require(p.transfer_policy, "请明确核实中转条件，不能沿用原有偏好。")
    quote = clean.get("preference", q.preference)
    require(
        quote in body and len(quote) >= 4 and _TRANSFER.search(quote),
        "请从本次客户原文摘录完整中转要求。",
    )
    if p.transfer_policy == "prefer_direct":
        require(not hard and _SOFT.search(quote), "请核对原文是否明确允许中转。")
    else:
        require(
            (not soft or hard) and not _CANCELLED.search(body) and (not hard or _HARD.search(quote)),
            "请核对原文是否明确要求全程禁止中转。",
        )
    return {"transfer_policy": p.transfer_policy, "excerpt": quote, "amendment": True}


def decisions(a, q, p, doc, clean, docs):
    require(doc["category"] == "client" and same_reference(q, doc), "请核对本票客户来件。")
    combined = p.accept + p.reject
    require(combined and len(set(combined)) == len(combined), "请选择核实项，同一项只能做一次决定。")
    require(set(p.patch) <= set(p.accept), "更正值需要同时采信。")
    condition = transfer(q, p, doc, clean, docs)
    observations = observed(sources(doc))
    checks = q.checks.copy()
    for key in combined:
        accepted = key in p.accept
        if accepted:
            require(
                doc["received_at"] >= q.checks.get(key, {}).get("received_at", ""),
                "请核对当前要求，不能直接沿用较早的来件。",
            )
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
            "received_at": doc["received_at"],
            "actor": a.id,
            "at": iso(a.at),
            "suggestion": str(p.suggestion) if p.suggestion else None,
            "resolution": p.resolution,
        }
    if condition:
        checks["preference"].update(condition)
    return checks
