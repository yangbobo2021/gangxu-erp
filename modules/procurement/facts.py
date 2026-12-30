# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Source semantics belong with the check. Never infer completeness from a displayed page."""

from collections import Counter
from decimal import Decimal
from core.contracts import COST, PROCURE
from core.evidence import Finding, Source


def origin(r):
    return dict(
        link=r["link"],
        version=r["link_version"],
        sha=r["sha"],
        basis=r["binding"],
        check=r["check_version"],
    )


def minimum(c):
    expected = c.inventory
    rates = c.rates
    actual = Counter((r["sha"], r["link"], r["link_version"]) for r in rates)
    if (
        not expected
        or actual != Counter(expected)
        or len({r["code"] for r in rates}) != len(rates)
        or any(r["transfer_pending"] for r in rates)
        or c.q["holds"]
        or c.q["missing"]
    ):
        return Finding("unknown", "无法证明全量。请对客主责先核对本轮来源、版本和待补条件。", {})
    eligible = [r for r in rates if r["eligible"]]
    if not eligible:
        return Finding("gap", "本轮没有可比方案。", {})
    least = min(Decimal(r["cost"]) for r in eligible)
    winners = sorted(r["code"] for r in eligible if Decimal(r["cost"]) == least)
    text = "、".join(winners) + (" 并列最低" if len(winners) > 1 else " 最低")
    return Finding(
        "verified",
        f"在本轮完整可比范围内，{text}，USD {least:.2f} / 票。未代表选用或订舱。",
        dict(
            minimum=f"{least:.2f}",
            codes=winners,
            checked=all(r["checked"] for r in eligible),
            eligible=len(eligible),
            basis=c.q["basis"],
            unit="USD/票",
        ),
        tuple(origin(r) for r in rates),
    )


def comparison(c):
    fields = "code cost chargeable days eligible checked transfer issues valid_before".split()
    items = [{k: r[k] for k in fields} for r in c.rates]
    return Finding(
        "verified" if items else "gap",
        "仅本人能核对的本票已关联回价，未证明完整。",
        dict(items=items),
        tuple(origin(r) for r in c.rates),
    )


def proof(c):
    items = []
    refs = []
    for r in c.rates:
        for s in r["transfer_sources"]:
            refs.append(dict(link=s["link"], version=s["link_version"], sha=s["sha"]))
            items.append(
                dict(
                    code=r["code"],
                    matches=s["verdict"] == "本批直飞补证相符",
                    linked=True,
                    verdict=s["verdict"],
                )
            )
    for s in c.supplements:
        refs.append(dict(sha=s["sha"], version=c.revision, link=s["parent_link"]))
        items.append(
            dict(
                code=s["code"],
                matches=s["matches"],
                linked=False,
                boxes=s["boxes"],
                kg=s["kg"],
                cbm=s["cbm"],
                verdict="批次相符，待人工关联" if s["matches"] else "与本票件重尺不符，不能采用",
            )
        )
    if not items:
        return Finding("gap", "未找到可对应本票回价的直飞补证。", {})
    return Finding(
        "verified" if all(i["matches"] for i in items) else "gap",
        "；".join(i["code"] + " " + i["verdict"] for i in items) + "。不代表舱位确认。",
        dict(items=items),
        tuple(refs),
    )


SOURCES = (
    Source(
        "rate.linked",
        "采购明细",
        "核对已关联回价成本、时效和核价状态，不查尚未归入的补证。",
        COST,
        comparison,
    ),
    Source(
        "rate.original",
        "供应商补证原件",
        "核对已关联及获准待关联的供应商补充来信，核对航线、直飞、适用批次和件重尺。",
        PROCURE,
        proof,
    ),
    Source("rate.total", "本轮最低总成本", "用独立来源清单核实完整可比范围及并列情况。", COST, minimum),
)
