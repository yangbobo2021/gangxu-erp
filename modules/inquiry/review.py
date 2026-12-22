# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""A field is verified only by a named human against one current source."""

from datetime import datetime
from decimal import Decimal
import re
from typing import Literal, get_args
from uuid import UUID

from core.contracts import Edit, Text, When, iso, require
from .sources import observed, sources
from . import instructions

Key = Literal["route", "service", "cargo", "boxes", "gross_kg", "volume_cbm", "ready_at", "preference"]
KEYS = get_args(Key)


class Verify(Edit):
    link: UUID
    accept: list[Key]
    reject: list[Key]
    patch: dict[Key, str | int] = {}
    resolution: Text | None = None
    suggestion: UUID | None = None
    resume_pricing: bool = False
    transfer_policy: Literal["prefer_direct", "no_transfer", "clarify"] | None = None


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
    return instructions.scope(q.reference, doc) == "active"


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


CLARIFICATION = "请向客户确认适用区段、经停不换机是否接受、同航班号换机是否接受。"
_PARTIAL = re.compile(
    r"前半程|后半程|第[一二三四五六七八九十0-9]+段|[首前后末]段|[某该本此]段|区段|段内|[前后]程"
    r"|(?:到达?|抵达|离开)(?![之以]?[前后])[^，。；,.;]{1,10}[之以]?[前后].{0,15}(?:中转|转机|转运)"
)
_AIRCRAFT = re.compile(r"换(?:乘|机|飞机|航班)|经停|航班号|更换(?:飞机|机型)|改换飞机")
_ALL = re.compile(
    r"(?:全程|全段|整段运输|全航程).{0,12}(?:禁止|不得|不接受|不允许|不能).{0,6}(?:中转|转运|转机)"
)


def needs_clarification(doc):
    body = doc["body"]
    return bool(_PARTIAL.search(body) or (_AIRCRAFT.search(body) and not _ALL.search(body)))


# A pause is evidence about a quantity even if no new number is available.
# Keep quantity and transport fields separate. "重量不变" does not reopen a prior decision.
QUANTITIES = {
    "gross_kg": re.compile(r"重量|毛重|称重|复称|过磅|重称|核重|改重|重磅|weight|kg\b|公斤|千克", re.I),
    "boxes": re.compile(r"箱数|件数|箱量|箱子数量|cartons?", re.I),
    "volume_cbm": re.compile(r"体积|方数|立方数|货方|volume", re.I),
}
_WAIT = re.compile(
    r"暂停|暂缓|待[重新]*核|暂不|先别|先不|尚未|待确认|还没|有待|先停|另行通知|暂勿|未核|未确认|不要改|请勿改|仅供参考|未定|暂估|勿用|不作数|不得修改|别改"
)
_UNCHANGED = re.compile(r"不变|保持原样|维持原值|无需更改|未变")


def unresolved(doc, numbers):
    fields = {h["field"] for h in numbers}
    open_fields = set()
    for line in re.split(r"[。；;！!\n]", doc["body"]):
        for key, mention in QUANTITIES.items():
            if not mention.search(line):
                continue
            if _WAIT.search(line) or (key not in fields and not _UNCHANGED.search(line)):
                open_fields.add(key)
    return open_fields


def check_quantities(q, doc, docs, values):
    # Examine all active sources, including a second message that repeats the old figure.
    # Never use the order of insertion as a tie-breaker between customer statements.
    if not values:
        return
    for other in docs:
        if (
            other["category"] != "client"
            or other["received_at"] < doc["received_at"]
            or not same_reference(q, other)
        ):
            continue
        numbers = (
            other["scoped_observations"] if "scoped_observations" in other else observed(sources(other))
        )
        pending = unresolved(other, numbers)
        require(not (pending & values.keys()), "客户尚未确认该数量，请等待明确的新来件。")
        if other["id"] == doc["id"]:
            continue
        for item in numbers:
            key = item["field"]
            if key in values:
                require(
                    Decimal(item["value"]) == Decimal(values[key]),
                    "存在同一时点矛盾或更新的数量依据，请核对并取得客户澄清。",
                )


def changes_transfer(doc, numbers):
    if needs_clarification(doc):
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
    if p.transfer_policy == "clarify":
        quote = clean.get("preference", "")
        require(len(quote) >= 4 and quote in body, "请摘录本票需要澄清的客户原话。")
        return {
            "decision": "clarification",
            "transfer_policy": "clarify",
            "value": None,
            "excerpt": quote,
            "amendment": True,
        }
    previous = q.checks.get("preference", {})
    require(
        not needs_clarification(doc)
        and not (previous.get("decision") == "clarification" and previous["link"] == doc["id"]),
        "这份来件不足以确认全程中转条件。" + CLARIFICATION,
    )
    active = _CANCELLED.sub("", body)
    hard = _HARD.search(active)
    soft = _SOFT.search(_HARD.sub("", active))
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
            not soft and not _CANCELLED.search(body) and _HARD.search(quote),
            "请核对原文是否明确要求全程禁止中转。",
        )
    return {"transfer_policy": p.transfer_policy, "excerpt": quote, "amendment": True}


def decisions(a, q, p, doc, clean, docs, *, amendment):
    require(doc["category"] == "client" and same_reference(q, doc), "请核对本票客户来件。")
    combined = p.accept + p.reject
    require(
        (combined or p.resume_pricing) and len(set(combined)) == len(combined),
        "请选择核实项，同一项只能做一次决定。",
    )
    require(set(p.patch) <= set(p.accept), "更正值需要同时采信。")
    if "service" in p.accept:
        instructions.validate_service(q, doc)
    condition = transfer(q, p, doc, clean, docs)
    observations = doc["scoped_observations"] if "scoped_observations" in doc else observed(sources(doc))
    check_quantities(q, doc, docs, {k: clean.get(k, getattr(q, k)) for k in p.accept if k in QUANTITIES})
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
        if accepted and key in QUANTITIES:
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
        if accepted and amendment:
            checks[key].update(amendment=True, amendment_version=amendment)
    if p.resume_pricing:
        checks["pricing"] = instructions.continuation(a, q, doc, amendment)
    if condition:
        checks["preference"].update(condition)
    return checks
