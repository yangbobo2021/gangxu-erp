# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Candidate extraction, source anchoring and independent numeric discrepancy checks."""

import re
from decimal import Decimal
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
    value: Text = Field(description="逐字取自引文。起讫机场填原文三字代码，数量只填该指标的数字。")
    source: Text
    quote: Text = Field(
        description="同一来源唯一的连续原文，必须包含完整 value。机场只引地名不含代码无效。"
    )


class Proposals(Input):
    items: list[Candidate] = Field(min_length=1, max_length=32)


def extract_skill():
    raw = Path(__file__).with_name("skills").joinpath("extract", "SKILL.md").read_text()
    return Skill.from_markdown("extract_source", "核对正文与装箱单", raw, Proposals)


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


def locate(source, quote):
    """Only whitespace can vary. Return the original span, never the normalized text."""
    if "\f" in quote:
        return None
    parts = re.split(r"[ \t\r\n]+", quote)
    pattern = r"[ \t\r\n]++".join(map(re.escape, parts))
    original = re.compile(pattern)
    match = original.search(source)
    if match is None or original.search(source, match.start() + 1):
        return None
    return match


# A table can omit the units on its total row. Only use that row for highlighting
# when the same page independently supplies all three measurements with units.
TOTAL = re.compile(
    r"^Total[ \t]+(?P<boxes>\d{1,14})[ \t]+(?P<gross_kg>\d{1,14}(?:\.\d{1,6})?)[ \t]+"
    r"(?P<volume_cbm>\d{1,14}(?:\.\d{1,6})?)[ \t]*$",
    re.I | re.M,
)


def amount_at(item, source, span, values):
    page = 1 + source[: span.start()].count("\f")
    checks = [h for h in values if h["source"] == item.source and h["page"] == page]

    def covers(index, token):
        return token == item.value and span.start() <= index and index + len(token) <= span.end()

    if any(h["field"] == item.field and covers(h["offset"], h["value"]) for h in checks):
        return True
    if item.source == "body":
        return False
    for row in TOTAL.finditer(source):
        if not covers(row.start(item.field), row[item.field]):
            continue
        return all(
            any(h["field"] == field and Decimal(h["value"]) == Decimal(value) for h in checks)
            for field, value in row.groupdict().items()
        )
    return False


def verify(proposals, texts):
    valid, invalid = [], []
    values = observed(texts)
    for item in proposals.items:
        source = texts.get(item.source, "")
        span = locate(source, item.quote)
        aligned = span is not None and item.value in span.group()
        if (
            aligned
            and item.field in {"origin", "destination"}
            and re.fullmatch("[a-zA-Z]{3}", item.value)
        ):
            # Boundaries must be checked against the original, even if the quote is only the code.
            code = re.compile(r"(?<![a-zA-Z0-9])" + re.escape(item.value) + r"(?![a-zA-Z0-9])")
            aligned = any(m.end() <= span.end() for m in code.finditer(source, span.start()))
        if aligned and item.field in PATTERNS:
            # A matching number on another line cannot vouch for these digits.
            aligned = amount_at(item, source, span, values)
        if aligned:
            valid.append(
                item.model_dump()
                | {
                    "quote": span.group(),
                    "offset": span.start(),
                    "page": 1 + source[: span.start()].count("\f"),
                }
            )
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
