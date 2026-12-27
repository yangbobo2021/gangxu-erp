# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Read only the supported archived service clauses. Silence is not a guarantee."""

from collections import Counter
from decimal import Decimal
import re


_VIA = re.compile(r"\b(?:this service|the flight) requires an? intermediate transfer\.", re.I)
_INLINE = re.compile(
    r"(?:^|\.\s+)(?:a )?nonstop (?:service|flight) with no (?:stops or transfers|transfers or stops) (?:is available|applies) "
    r"(?:under this rate )?for ([\w-]+), (?:for )?all weights in the (?:stated|quoted) range\.",
    re.I,
)
_BATCH = re.compile(
    r"for (?P<reference>[\w-]+), (?P<boxes>\d{1,6}) cartons?, (?P<kg>\d+(?:\.\d+)?) kg "
    r"and (?P<cbm>\d+(?:\.\d+)?) m[3³], (?P<code>[A-Z]+-\d+) (?:covers|includes) (?:a )?nonstop (?:flight|service) "
    r"from (?P<origin>[A-Z]{3}) to (?P<dest>[A-Z]{3}) without (?:intermediate )?(?:stops or transfers|transfers or stops)\. "
    r"(?:our )?(?:existing )?rates, service window and validity (?:remain|are) unchanged\."
    r"(?P<unreserved> No space has been reserved\.)?",
    re.I,
)
_ORIGINAL_ONLY = re.compile(
    r"only to the original (\d{1,6}) cartons?, (\d+(?:\.\d+)?) kg, (\d+(?:\.\d+)?) m[3³]", re.I
)


def _shipment(q, boxes, kg, cbm):
    return (
        int(boxes) == q["boxes"]
        and Decimal(kg) == Decimal(q["gross_kg"])
        and Decimal(cbm) == Decimal(q["volume_cbm"])
    )


def _text(doc):
    # Ignore only the exercise footer. Do not discard qualifications or quoted corrections.
    return " ".join(doc["body"].removesuffix("[虚构演练资料，禁止实际发送]").split())


def group(docs):
    """Separate supplements from offers, including orphan or malformed replies."""
    rates, replies = [], {}
    for d in docs:
        if d["category"] != "supplier":
            continue
        if d.get("reply_to") or re.match(r"^re\s*:", d["subject"], re.I) or _BATCH.fullmatch(_text(d)):
            if d.get("reply_to"):
                replies.setdefault((d["sender"], d["reply_to"]), []).append(d)
        else:
            rates.append(d)
    return rates, replies


def _matches(q, d, rate, reply, m):
    return not (
        not re.match(r"^re\s*:\s*" + re.escape(rate["code"]) + r"\b", reply["subject"], re.I)
        or m["code"] != rate["code"]
        or reply["received_at"] < d["received_at"]
        or reply["message_id"] == d["message_id"]
        or m["reference"] != q["reference"]
        or (m["origin"] + "-" + m["dest"]) != q["route"]
    )


def pending_supplements(q, docs, rates, replies):
    """Offer a reference for human review. Never invent a link or count a quote."""
    parents, _ = group(docs)
    counts = Counter(p["message_id"] for p in parents)
    offers = {r["link"]: r for r in rates}
    for parent in parents:
        key = parent["message_id"]
        rate = offers.get(parent["id"])
        if not rate or counts[key] != 1 or parent["inquiry"] != q["id"]:
            continue
        for reply in replies.get((parent["sender"], key), ()):
            m = _BATCH.fullmatch(_text(reply))
            if m and _matches(q, parent, rate, reply, m):
                yield {
                    k: reply[k] for k in ("filename", "subject", "sender", "received_at", "sha")
                } | dict(
                    code=rate["code"],
                    parent_link=rate["link"],
                    supplier=rate["supplier"],
                    terms=reply["body"],
                    boxes=int(m["boxes"]),
                    kg=m["kg"],
                    cbm=m["cbm"],
                    unreserved=bool(m["unreserved"]),
                    matches=_shipment(q, m["boxes"], m["kg"], m["cbm"]),
                )


def _check(q, d, rate, reply):
    m = _BATCH.fullmatch(_text(reply))
    if not m:
        return "补证条款待核"
    if reply["inquiry"] != q["id"] or not _matches(q, d, rate, reply, m):
        return "补证与本票、回价或路线不符"
    if not _shipment(q, m["boxes"], m["kg"], m["cbm"]):
        return "补证件数、毛重或体积与本票不符"
    return None


def assess_transfer(q, doc, rate, replies):
    body = _text(doc)
    issues = rate["issues"]
    if original := _ORIGINAL_ONLY.search(body):
        if not _shipment(q, *original.groups()):
            issues.append("仅适用于原货量，与当前件重尺不符")
    via = _VIA.search(body)
    inline = _INLINE.search(body)
    if inline and inline[1] != q["reference"]:
        issues.append("直飞条款限定其他客户参考")
        inline = None
    # An additional contradictory or unsupported route clause needs human reconciliation.
    rest = _INLINE.sub("", body, count=1)
    unclear = re.search(
        r"\b(?:nonstop|transfers?|stops?|connecting|connections?|direct|withdrawn|cancelled|except|via|invalid|unavailable|change of aircraft)\b",
        rest,
        re.I,
    )
    sources = []
    pending = []
    for reply in replies:
        problem = _check(q, doc, rate, reply)
        if problem:
            pending.append(problem)
        sources.append(
            {
                "link": reply["id"],
                "link_version": reply["version"],
                "sha": reply["sha"],
                "verdict": problem or "本批直飞补证相符",
            }
        )
    if via:
        state = "需要中转"
        reason = "回价明确需要中转，与全程禁转要求冲突"
    elif pending or unclear:
        state = "中转条件待核"
        reason = "、".join(dict.fromkeys(pending)) or "直飞条款有疑义，待核"
    elif inline or sources:
        state = "全程直飞有据"
        reason = None
    else:
        state = "缺直飞证明"
        reason = "缺少本票本方案全程直飞证明，待核"
    wait = None
    if not issues and q["transfer_policy"] == "no_transfer" and reason and not via:
        wait = "待补证"
    if q["transfer_policy"] == "no_transfer" and reason:
        issues.append(reason)
    elif q["transfer_policy"] == "clarify" or any(
        h.get("notes", {}).get("preference") for h in q["holds"]
    ):
        if not issues:
            wait = "待澄清"
        issues.append("中转限制待客户澄清，供应商补证不能替代客户确认")
    elif not q["transfer_policy"]:
        issues.append("客户中转要求待核实")
    rate.update(
        transfer=state,
        transfer_pending=wait,
        transfer_sources=sources,
        reply_revision=doc.get("reply_revision", 0),
        applicable=not issues,
    )
