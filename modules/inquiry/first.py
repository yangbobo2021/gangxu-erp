# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""A narrow extraction skill and independent checks for units, corrections and location."""

from decimal import Decimal
from pathlib import Path
import re
from typing import Literal

from pydantic import Field
from pydantic.json_schema import SkipJsonSchema

from core.agent import Skill
from core.contracts import Input, Text
from . import measurements
from .measurements import MEASURES, NET
from .sources import locate


class Fact(Input):
    field: (
        Literal[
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
        ]
        | SkipJsonSchema[Literal["special"]]
    )  # Continue checking values from earlier proposals.
    source: Text
    quote: Text
    value: Text


class Statement(Input):
    """Use the original words once. The sender's statement is not a second, inferred value."""

    field: Literal["special"]
    source: Text
    quote: Text


class Offer(Input):
    items: list[Fact | Statement] = Field(max_length=48)


def skill():
    raw = Path(__file__).parent.joinpath("skills/intake/SKILL.md").read_text()
    return Skill.from_markdown("propose_intake", "逐项引用未登记的客户来件", raw, Offer)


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
    return _cells(texts, cells, reference) + measurements.observe(
        {k: v for k, v in texts.items() if k not in cells}
    )


def verify(answer, sources, cells=None, reference=""):
    observed = observe(sources, cells, reference)
    items, invalid = [], []
    for fact in Offer.model_validate(answer).items:
        raw = sources.get(fact.source, "")
        span = locate(raw, fact.quote)
        if not span:
            invalid.append(dict(field=fact.field, reason="原文引句无法唯一定位"))
            continue
        value = span.group() if isinstance(fact, Statement) else fact.value
        if value not in span.group():
            invalid.append(dict(field=fact.field, reason="取值不在原文引句内"))
            continue
        if INJECTION.search(value):
            invalid.append(dict(field=fact.field, reason="含有待人工核查的操作指令"))
            continue
        index = span.start() + span.group().index(value)
        matched = {}
        if fact.field in MEASURES:
            matched = next(
                (
                    m
                    for m in observed
                    if m["source"] == fact.source
                    and m["field"] == fact.field
                    and m["offset"] == index
                    and m["value"] == value
                ),
                None,
            )
            if not matched:
                invalid.append(dict(field=fact.field, reason="数量、用途或单位待核"))
                continue
        if fact.field in {"origin", "destination", "reference"} and re.fullmatch(
            r"[A-Za-z0-9_-]+", value
        ):
            if re.search(r"[A-Za-z0-9_-]$", raw[:index]) or re.match(
                r"[A-Za-z0-9_-]", raw[index + len(value) :]
            ):
                invalid.append(dict(field=fact.field, reason="请核实原始代码"))
                continue
        items.append(
            fact.model_dump()
            | dict(
                quote=span.group(),
                value=value,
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
