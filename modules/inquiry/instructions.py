# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Conservative boundaries for the supported reference format. No automatic acceptance."""

import re
from core.contracts import iso, require

_UNTOUCHED = re.compile(
    r"保持原(?:样|状|来|定)|原封不动|沿用原|照旧|维持(?:原|不变)|未变|无需更改|不(?:动|变|改|调整|做调整|作变更)|"
    r"(?:别|不要|请勿|不用|无需|不需|不得|不必|暂不)(?:再|做|作|进行)?(?:改|变更|修改|动|调整|处理|更新)|"
    r"不受影响|没有变化|无变化|无变更|unchanged",
    re.I,
)
_QUOTE = re.compile(r"价(?:格|钱)?|报价|核价|比价|费用|选用|确认方案|选定|price|quot(?:e|ation)", re.I)
_STOP = re.compile(
    r"暂停|暂缓|暂时不|暂不|暂勿|先不|先别|停下|停止|请勿|不要|不得|取消|撤回|待我|等我|"
    r"先等|稍后再|暂且不|(?:不能|不可|不允许|尚未获准|未授权)(?:再|直接)?(?:恢复|继续|重新)|hold|do not|pause",
    re.I,
)
_CONTINUE = re.compile(
    r"(?:可以|请|允许)?(?:重新|恢复|继续)(?:按原(?:范围|条件|约定))?(?:确认|核对)?(?:报价|核价|价格|比价|选用)|"
    r"(?:可以|请|允许)确认(?:报价|价格)|resume (?:pricing|quotation)",
    re.I,
)
_AIRPORT = re.compile(r"机场到机场|仅到机场|只到机场|机场至机场|airport to airport", re.I)
# Strip only an explicitly excluded list of services. A second clause can order
# delivery even when the same sentence excludes customs clearance. "Warehouse"
# alone identifies a location, not a change of destination.
_DELIVERY = (
    r"送仓|送货|派送|配送|送至|送到|送入|到门|到仓|到库|入仓|运输到|送门|"
    r"(?:送|运|交)(?:往|至|到)?(?:指定|客户|收货人)?(?:仓库|库房)|"
    r"to door|delivery|deliver to|to (?:the )?warehouse"
)
_ITEM = (
    r"(?:(?:出口|进口|目的港|目的地|起运地|末端|上门|当地|境外|机场|海关|国内|国外)的?)*"
    rf"(?:{_DELIVERY}|门到|清关|报关|上门取件|提货|陆运|仓储|拖车|door[- ]to)"
)
_EXTENDED = re.compile(_ITEM, re.I)
_EXCLUDED = re.compile(
    r"(?:不含|不包括|无需|不用|不需要|不再|取消|不要求|不做|不提供|不安排)"
    r"(?:安排|提供|办理|负责|包括|含)?\s*" + _ITEM + r"(?:\s*(?:、|和|及|以及|与|或)\s*" + _ITEM + r")*",
    re.I,
)
_SERVICE = re.compile(
    r"(?:变更|更改|调整|取消|改成|改为).{0,9}(?:服务|范围|运输方式|目的地)|(?:服务|范围|运输方式|目的地).{0,6}(?:改|变更|调整|取消)"
)


# "Date unchanged, weight revised" still includes a positive instruction.
_CHANGE = re.compile(
    r"改[成为到至]|修[订改]|更[改正新]|调整|增加|减少|变更|取消|暂停|撤回|要求|恢复|"
    r"\d\s*(?:kg|公斤|千克|箱|件|方|m³|cbm)|\d{1,2}:\d{2}|\b(?:change|revise|update)\b",
    re.I,
)
_ARCHIVE = re.compile(
    r"(?:仅|只|供|作|用于)?(?:留档|存档|备查)|旧附件|老附件|for (?:your )?records?", re.I
)


def reaffirmed(text):
    """Positive continuity for the named field, even if other terms change."""
    return bool(_UNTOUCHED.search(text) and not re.search(r"是否|[?？]|吗|并非|不是不", text))


def unchanged(text):
    # A whole shipment can only be set aside if nothing else is changing.
    return reaffirmed(text) and not _CHANGE.search(_UNTOUCHED.sub("", text))


def for_records(title, body):
    return bool(_ARCHIVE.search(title + "\n" + body) and unchanged(body))


def scope(reference, doc):
    """Return active, unrelated or ambiguous. An attachment alone cannot assign a change."""
    exact = re.escape(reference)
    stem = re.sub(r"\d+$", "", reference)
    sibling = re.escape(stem) + r"\d+" if stem and stem != reference else exact
    pattern = re.compile(r"(?<![A-Za-z0-9_-])(?:" + exact + "|" + sibling + r")(?![A-Za-z0-9_-])", re.I)
    text = doc["body"]
    matches = list(pattern.finditer(text))
    if not matches:
        text = doc.get("subject", "")
        matches = list(pattern.finditer(text))
    if not matches:
        return "ambiguous"
    references = {m[0].casefold() for m in matches}
    expected = reference.casefold()
    if expected not in references:
        return "unrelated"
    if len(references) == 1:
        return "active"
    active = set()
    for i, m in enumerate(matches):
        stop = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        clause = re.split(r"[。；;\n]", text[m.end() : stop].strip(" ：:"))[0]
        if not unchanged(clause):
            active.add(m[0].casefold())
    if expected not in active:
        return "unrelated"
    return "active" if len(active) == 1 else "ambiguous"


def instructions(doc):
    text = doc["body"]
    services = _EXCLUDED.sub("", text)
    expanded = bool(_EXTENDED.search(services))
    original = bool(_AIRPORT.search(text)) and not expanded
    stopped = bool(_STOP.search(text) and _QUOTE.search(text))
    return {
        "outside": bool(expanded or (_SERVICE.search(text) and not original)),
        "delivery": bool(re.search(_DELIVERY, services, re.I)),
        "airport": original,
        "pause": stopped,
        "continue": bool(_CONTINUE.search(text) and not stopped),
    }


def validate_service(q, doc):
    state = instructions(doc)
    require(not state["outside"], "客户要求超出机场到机场范围，不能沿用本次条件。")
    if doc["received_at"] != iso(q.received_at) or any("service" in h["fields"] for h in q.holds):
        require(state["airport"], "请核对客户明确恢复机场到机场范围的原件。")


def remaining(issue, fields, **updated):
    """Narrow a pending instruction without rewriting the historic event."""
    notes = issue.get("notes", {}) | updated
    active = {key: notes[key] for key in fields if key in notes}
    return issue | {
        "fields": fields,
        "notes": active,
        "clarification": "".join(dict.fromkeys(active.values())),
    }


def continuation(a, q, doc, amendment):
    pending = [h for h in q.holds if "pricing" in h["fields"]]
    require(
        amendment
        and pending
        and doc["received_at"] > max(h["received_at"] for h in pending)
        and instructions(doc)["continue"],
        "请先取得本票较新的明确恢复核价原件，并核对客户更改授权。",
    )
    return {
        "decision": "accepted",
        "link": doc["id"],
        "source": doc["sha"],
        "link_version": doc["version"],
        "actor": a.id,
        "at": iso(a.at),
        "amendment": True,
        "amendment_version": amendment,
        "received_at": doc["received_at"],
        "prior_holds": [remaining(h, ["pricing"]) for h in pending],
    }
