# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Candidate extraction, source anchoring and independent numeric discrepancy checks."""

import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Literal

from pydantic import Field

from core.agent import Skill
from core.contracts import Input, Text


class Candidate(Input):
    field: Literal[
        "reference",
        "origin",
        "destination",
        "cargo",
        "boxes",
        "gross_kg",
        "volume_cbm",
        "ready_at",
        "preference",
        "due_at",
        "contact",
    ]
    value: Text
    source: Text
    quote: Text


class Proposals(Input):
    items: list[Candidate] = Field(min_length=1, max_length=32)


def extract_skill():
    raw = Path(__file__).with_name("skills").joinpath("extract", "SKILL.md").read_text()
    return Skill("extract_source", "核对正文与装箱单", raw.split("-->")[-1].strip(), Proposals)


def sources(doc):
    data = {"body": doc["body"].replace("\r\n", "\n")}
    for part in doc["parts"]:
        if part["type"] == "application/pdf":
            data[f"p{part['number']}"] = part["text"]
    return data


PATTERNS = {
    "gross_kg": r"(?<![\d.])(\d+(?:\.\d+)?)\s*(?:kg|千克|公斤)\b",
    "volume_cbm": r"(?<![\d.])(\d+(?:\.\d+)?)\s*(?:m³|m3|立方米)",
    "boxes": r"(?<![\d.])(\d+)\s*(?:箱|cartons?\b)",
}


def observed(texts):
    result = []
    for section, raw in texts.items():
        for field, pat in PATTERNS.items():
            for match in re.finditer(pat, raw, re.I):
                result.append(
                    {
                        "field": field,
                        "source": section,
                        "value": match[1],
                        "quote": match[0],
                        "offset": match.start(),
                        "page": 1 + raw[: match.start()].count("\f"),
                    }
                )
    return result


def verify(proposals, texts):
    valid, invalid = [], []
    values = observed(texts)
    for item in proposals.items:
        source = texts.get(item.source, "")
        start = source.find(item.quote)
        aligned = start >= 0 and item.value in item.quote
        if item.field in PATTERNS:
            try:
                aligned = aligned and any(
                    h["field"] == item.field
                    and h["source"] == item.source
                    and Decimal(h["value"]) == Decimal(item.value)
                    for h in values
                )
            except InvalidOperation:
                aligned = False
        if aligned:
            valid.append(item.model_dump() | {"offset": start, "page": 1 + source[:start].count("\f")})
        else:
            invalid.append(item.model_dump() | {"reason": "原件定位或数值未通过核对"})
    conflicts = {
        k: sorted({h["value"] for h in values if h["field"] == k})
        for k in PATTERNS
        if len({Decimal(h["value"]) for h in values if h["field"] == k}) > 1
    }
    missing = sorted(
        set(Candidate.model_fields["field"].annotation.__args__) - {h["field"] for h in valid}
    )
    return {
        "items": valid,
        "invalid": invalid,
        "conflicts": conflicts,
        "checks": values,
        "missing": missing,
    }
