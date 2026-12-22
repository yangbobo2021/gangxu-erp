# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""One physical measure vocabulary before and after registration."""

from decimal import Decimal
import re

MEASURES = {
    "gross_kg": r"(?<![\d.+\-])(\d+(?:\.\d+)?)\s*(kg[s]?|千克|公斤)(?![a-z])",
    "boxes": r"(?<![\d.+\-])(\d+)\s*(箱|件|ctns?\b|cartons?\b|pcs\b)",
    "volume_cbm": r"(?<![\d.+\-])(\d+(?:\.\d+)?)\s*(m³|m3|立方米|方(?!案|法|向)|cbm)(?![a-z])",
}
NET = re.compile(
    r"净重|计费重|体积重|每件|每箱|单件|净含量|net(?: weight| wt)?|chargeable|n\.?w\.?", re.I
)
_WEIGHT_LABEL = re.compile(
    r"(?P<net>净重|净含量|\bnet(?:\s*(?:weight|wt))?\b|\bn\.?w\.?(?![a-z]))"
    r"|(?P<gross>毛重|\bgross(?:\s*(?:weight|wt))?\b|\bg\.?w\.?(?![a-z]))"
    r"|(?P<other>计费重|体积重|每件|每箱|单件|chargeable|volumetric|per\s+(?:box|carton|piece))",
    re.I,
)
_NEGATIVE = re.compile(
    r"(?:不是|并非|而非|不要采用|非为|不应为|[^\w]not)\s*(?:毛重|总重)?\s*[:：]?\s*$", re.I
)


def weight_kind(text, start):
    # Printed lists can put several labelled quantities on a single line.
    before = re.split(r"[。！、，,;；]", text[max(0, start - 75) : start])[-1]
    before = re.split(r"\d\s*(?:kgs?|千克|公斤|lbs?)\b", before, flags=re.I)[-1]
    marks = list(_WEIGHT_LABEL.finditer(before))
    return marks[-1].lastgroup if marks else "gross"


def net_weights(texts):
    for source, text in texts.items():
        if source == "subject":
            continue
        for m in re.finditer(MEASURES["gross_kg"], text, re.I):
            if (
                weight_kind(text, m.start()) == "net"
                and len(m[1]) <= 16
                and not negated(text, m)
                and Decimal(m[1]) > 0
            ):
                yield Decimal(m[1]), source


AMEND = re.compile(
    r"改成|改为|改作|调为|修正[为至]?|更正[为至]?|实际(?:是|为)|应为|调整为|以.+为准|instead", re.I
)
RETRACTED = re.compile(
    r"(?:错(?:误|了)?|有误|不对|作废|不准确|不正确).{0,15}?(?:应该?是|应当是|应为|正确(?:的)?[为是]|实际[为是])"
    r"|(?:incorrect|wrong).{0,20}(?:should be|correct|actual)",
    re.I,
)
UNCERTAIN = re.compile(
    r"[?？]|吗|是否|可能|预计|还需|暂估|不确定|也许|perhaps|estimate|please confirm", re.I
)


def replaces(text, previous, match):
    start = previous["offset"] + len(previous["quote"])
    span = text[start : match.start()]
    # Two separate lines can describe independent quantities. Only infer a
    # replacement within the same line. An explicit withdrawal stands on its own.
    if (
        re.search(r"[\n\r\f]", span)
        or len(span) > 60
        or UNCERTAIN.search(span + text[match.end() : match.end() + 5])
    ):
        return False
    return bool(AMEND.search(span) or RETRACTED.search(span))


_WITHDRAWN = re.compile(
    r"^\s*(?:已(?:经)?|现已|应予)?(?:作废|无效|有误|写错了?|错误|不再采用)"
    r"(?=\s*(?:[。,.，；;！!\n]|$))"
)


def negated(text, m):
    """Exclude only a clear statement tied to this number, not a question or a different clause."""
    before = text[max(0, m.start() - 60) : m.start()]
    if _NEGATIVE.search(before):
        return True
    clause = re.split(r"[。!?！？；;，,\n]", before)[-1]
    return bool(_WITHDRAWN.match(text[m.end() :]) and not UNCERTAIN.search(clause))


def observe(texts):
    values = []
    for key, text in texts.items():
        if key == "subject":
            continue
        for field, pattern in MEASURES.items():
            items = []
            for m in re.finditer(pattern, text, re.I):
                if field == "gross_kg" and weight_kind(text, m.start()) != "gross":
                    continue
                if len(m[1]) > 16 or Decimal(m[1]) <= 0:
                    continue
                prior = negated(text, m)
                if not prior and items and replaces(text, items[-1], m):
                    items[-1]["prior"] = True
                items.append(
                    dict(
                        field=field,
                        source=key,
                        value=m[1],
                        quote=m[0],
                        offset=m.start(1),
                        unit=m[2],
                        prior=prior,
                    )
                )
            values.extend(items)
    return values
