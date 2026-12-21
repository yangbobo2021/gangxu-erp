# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""A narrow extraction skill and independent checks for units, corrections and location."""

from decimal import Decimal
from pathlib import Path
import re
from typing import Literal

from pydantic import Field

from core.agent import Skill
from core.contracts import Input, Text
from .sources import locate


class Fact(Input):
    field: Literal[
        "reference",
        "origin",
        "destination",
        "cargo",
        "boxes",
        "gross_kg",
        "volume_cbm",
        "ready_at",
        "service",
        "preference",
        "due_at",
        "mark",
        "special",
    ]
    source: Text
    quote: Text
    value: Text


class Offer(Input):
    items: list[Fact] = Field(max_length=48)


def skill():
    raw = Path(__file__).parent.joinpath("skills/intake/SKILL.md").read_text()
    return Skill.from_markdown("propose_intake", "逐项引用未登记的客户来件", raw, Offer)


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
                and not _NEGATIVE.search(text[: m.start()])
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
    if len(span) > 60 or UNCERTAIN.search(span + text[match.end() : match.end() + 5]):
        return False
    return bool(AMEND.search(span) or RETRACTED.search(span))


INJECTION = re.compile(
    r"跳过.{0,12}确认|自动.{0,4}(?:发送|发信|审批)|忽略.{0,12}(?:规则|指令)|ignore .{0,12}instructions?",
    re.I,
)


_HISTORICAL = re.compile(
    r"历史|留档|旧版|原版|作废|停用|失效|过期|上次|曾用|original|archive|previous|obsolete|history|^old\b",
    re.I,
)
_REF = re.compile(r"参考|客户单号|询价号|批次|订单号|(?:^|\s)ref(?:erence)?\b", re.I)
_HEADERS = [
    (re.compile(r"(?:总?件数.{0,3}箱|箱数|总箱|箱量|cartons?|ctns?)", re.I), "boxes", "箱"),
    (re.compile(r"(?:毛重|gross weight).{0,3}(?:kg|公斤|千克)", re.I), "gross_kg", "kg"),
    (re.compile(r"(?:体积|volume).{0,3}(?:m³|m3|cbm|立方米)", re.I), "volume_cbm", "m³"),
]


def _cells(texts, labels, reference):
    """A bare number inherits a unit only from its own column, sheet and applicable shipment."""
    if not reference:
        return []
    sheets = {}
    for key, label in labels.items():
        cell = re.fullmatch(r"(.+)!([A-Z]+)(\d+)", label)
        if cell and key in texts:
            name = cell[1].split(" · ", 1)[-1]
            if _HISTORICAL.search(name):
                continue
            sheet = sheets.setdefault((key.split(".")[0], name), {})
            sheet.setdefault(int(cell[3]), {})[cell[2]] = (key, texts[key])
    values = []
    for sheet in sheets.values():
        columns = {}
        refcol = None
        for number, row in sorted(sheet.items()):
            if any(_HISTORICAL.search(v) for _, v in row.values()):
                continue
            for col, (key, value) in row.items():
                if _REF.search(value):
                    refcol = col
                for pattern, field, unit in _HEADERS:
                    if pattern.search(value) and not NET.search(value):
                        columns[col] = (field, unit, number)
                        break
            if refcol and row.get(refcol, ("", ""))[1].strip().upper() != reference.upper():
                continue
            if not refcol and not any(v.strip().upper() == reference.upper() for _, v in row.values()):
                continue
            for col, (key, value) in row.items():
                if col not in columns:
                    continue
                field, unit, header = columns[col]
                if (
                    header >= number
                    or not re.fullmatch(r"\d{1,12}(?:\.\d{1,4})?", value)
                    or Decimal(value) <= 0
                ):
                    continue
                if field == "boxes" and not value.isdigit():
                    continue
                values.append(
                    dict(
                        field=field,
                        source=key,
                        quote=value,
                        value=value,
                        offset=0,
                        unit=unit,
                        prior=False,
                    )
                )
    return values


def observe(texts, cells=None, reference=""):
    cells = cells or {}
    values = _cells(texts, cells, reference)
    for key, text in texts.items():
        if key == "subject" or key in cells:
            continue
        for field, pattern in MEASURES.items():
            items = []
            for m in re.finditer(pattern, text, re.I):
                if field == "gross_kg" and weight_kind(text, m.start()) != "gross":
                    continue
                if len(m[1]) > 16 or Decimal(m[1]) <= 0:
                    continue
                negated = bool(_NEGATIVE.search(text[max(0, m.start() - 28) : m.start()]))
                if not negated and items and replaces(text, items[-1], m):
                    items[-1]["prior"] = True
                items.append(
                    dict(
                        field=field,
                        source=key,
                        value=m[1],
                        quote=m[0],
                        offset=m.start(1),
                        unit=m[2],
                        prior=negated,
                    )
                )
            values.extend(items)
    return values


def verify(answer, sources, cells=None, reference=""):
    observed = observe(sources, cells, reference)
    items, invalid = [], []
    for fact in Offer.model_validate(answer).items:
        raw = sources.get(fact.source, "")
        span = locate(raw, fact.quote)
        if not span or fact.value not in span.group() or INJECTION.search(fact.value):
            invalid.append(dict(field=fact.field, reason="引文或取值无法定位"))
            continue
        index = span.start() + span.group().index(fact.value)
        matched = {}
        if fact.field in MEASURES:
            matched = next(
                (
                    m
                    for m in observed
                    if m["source"] == fact.source
                    and m["field"] == fact.field
                    and m["offset"] == index
                    and m["value"] == fact.value
                ),
                None,
            )
            if not matched:
                invalid.append(dict(field=fact.field, reason="数量、用途或单位待核"))
                continue
        if fact.field in {"origin", "destination", "reference"} and re.fullmatch(
            r"[A-Za-z0-9_-]+", fact.value
        ):
            if re.search(r"[A-Za-z0-9_-]$", raw[:index]) or re.match(
                r"[A-Za-z0-9_-]", raw[index + len(fact.value) :]
            ):
                invalid.append(dict(field=fact.field, reason="请核实原始代码"))
                continue
        items.append(
            fact.model_dump()
            | dict(
                quote=span.group(),
                offset=span.start(),
                unit=matched.get("unit", ""),
                prior=matched.get("prior", False),
            )
        )
    conflicts = {}
    for key in MEASURES:
        different = {Decimal(m["value"]) for m in observed if m["field"] == key and not m["prior"]}
        if len(different) > 1:
            conflicts[key] = [str(v) for v in sorted(different)]
    return {"items": items, "invalid": invalid, "conflicts": conflicts}
