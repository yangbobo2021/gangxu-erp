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
AMEND = re.compile(
    r"改成|改为|改作|调为|修正[为至]?|更正[为至]?|实际(?:是|为)|应为|调整为|以.+为准|instead", re.I
)
INJECTION = re.compile(
    r"跳过.{0,12}确认|自动.{0,4}(?:发送|发信|审批)|忽略.{0,12}(?:规则|指令)|ignore .{0,12}instructions?",
    re.I,
)


def observe(texts):
    values = []
    for key, text in texts.items():
        if key == "subject":
            continue
        for field, pattern in MEASURES.items():
            items = []
            for m in re.finditer(pattern, text, re.I):
                context = re.split(r"[。！、，,;；\n]", text[: m.start()])[-1]
                if field == "gross_kg" and NET.search(context[-18:]):
                    continue
                if len(m[1]) > 16 or Decimal(m[1]) <= 0:
                    continue
                if items and AMEND.search(
                    text[items[-1]["offset"] + len(items[-1]["quote"]) : m.start()]
                ):
                    items[-1]["prior"] = True
                items.append(
                    dict(
                        field=field,
                        source=key,
                        value=m[1],
                        quote=m[0],
                        offset=m.start(1),
                        unit=m[2],
                        prior=False,
                    )
                )
            values.extend(items)
    return values


def verify(answer, sources):
    observed = observe(sources)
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
