# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Source semantics belong with the check. Never infer completeness from a displayed page."""

from collections import Counter
from decimal import Decimal
from core.contracts import COST, PROCURE, SALES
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


def linked_origins(rows):
    for r in rows:
        yield origin(r)
        for s in r["transfer_sources"]:
            yield dict(link=s["link"], version=s["link_version"], sha=s["sha"])


def comparison(c):
    fields = "code cost chargeable days eligible checked transfer issues valid_before".split()
    items = [{k: r[k] for k in fields} for r in c.rates]
    return Finding(
        "verified" if items else "gap",
        "仅比较已关联回价，直飞状态未计入待关联证明。",
        dict(items=items),
        tuple(linked_origins(c.rates)),
    )


def conditions(c):
    """A sales colleague can ask procurement for proof without learning about their inbox."""
    rows = [r for r in c.rates if r["eligible"] or r["transfer_pending"]]
    if not rows or c.q["holds"] or c.q["missing"]:
        return Finding("unknown", "请对客主责核实本批条件和回价范围后，再请采购核对直飞证明。", {})
    notes = []
    missing = []
    for row in rows:
        if row["transfer"] in {"需要中转", "全程直飞有据"}:
            notes.append(row["code"] + " " + row["transfer"])
        else:
            missing.append(row["code"])
    if missing:
        notes.append("、".join(missing) + " 的已关联材料不足以证明直飞")
        notes.append(
            f"请采购核实本批 {c.q['boxes']} 箱、{c.q['gross_kg']} kg、{c.q['volume_cbm']} m³ 的直飞依据及适用条件，交回核价结论"
        )
    return Finding(
        "gap" if missing else "verified",
        "。".join(notes) + "。不能据此承诺舱位。",
        dict(missing=missing, items=[dict(code=r["code"], transfer=r["transfer"]) for r in rows]),
        tuple(linked_origins(rows)),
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
                verdict="直飞补证与本批次相符，待人工关联"
                if s["matches"]
                else "直飞补证与本票件重尺不符，不能用它证明直飞",
            )
        )
    if not items:
        return Finding("gap", "未找到可对应本票回价的直飞补证。", {})
    return Finding(
        "verified" if all(i["matches"] for i in items) else "gap",
        "。".join(
            i["code"] + " " + (f"原件 {i['kg']} kg，" if "kg" in i else "") + i["verdict"] for i in items
        )
        + "。不代表舱位确认。",
        dict(items=items),
        tuple(refs),
    )


def explain(focus, alternative, readings):
    """Only compose receipt-backed sentences. No model-supplied amounts or status claims."""
    from core.contracts import require, found

    supporting = [item for r in readings if r["source"] == "rate.linked" for item in r["value"]["items"]]

    def one(code):
        return found(next((r for r in supporting if r["code"] == code), None))

    # A route comparison can be useful before procurement has attested either cost.
    by_route = {
        item["code"]
        for r in readings
        if r["source"] == "rate.conditions"
        for item in r["value"]["items"]
    }
    comparing = {focus, alternative} - {""}
    cost_ready = {r["code"] for r in supporting if r["checked"] and r["eligible"]}
    if by_route and not comparing <= cost_ready:
        require(
            focus in by_route and (not alternative or alternative != focus and alternative in by_route)
        )
        return ""  # Conditions already describe each route and the exact gap.
    originals = {
        item["code"] for r in readings if r["source"] == "rate.original" for item in r["value"]["items"]
    }
    if originals and focus in originals and not comparing <= cost_ready:
        if not alternative:
            return ""
        actual, other = one(focus), one(alternative)
        require(focus != alternative and actual["eligible"] and other["eligible"])
        return f"对照 {alternative}，该回价{other['transfer']}。费用仍需核价。"
    if not supporting:
        require(not alternative)
        return ""
    actual = one(focus)
    if not actual["eligible"] or not actual["checked"]:
        require(not alternative)
        return f"{focus} 当前仍需核实适用条件或成本。"
    transfer = actual["transfer"] if actual["transfer"] != "缺直飞证明" else "已关联材料尚未证明直飞"
    text = (
        f"请优先核对 {focus}，{transfer}，已核成本 USD {actual['cost']} / 票，预计 {actual['days']} 天。"
    )
    if alternative:
        other = one(alternative)
        require(focus != alternative and other["eligible"] and other["checked"])
        diff = Decimal(actual["cost"]) - Decimal(other["cost"])
        days = int(actual["days"]) - int(other["days"])
        price = ("多" if diff > 0 else "少") + f" USD {abs(diff):.2f}" if diff else "相同"
        duration = ("慢" if days > 0 else "快") + f" {abs(days)} 天" if days else "用时相同"
        text += f"与 {alternative} 相比，成本{price}，预计{duration}。"
    return text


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
    Source(
        "rate.conditions",
        "本批直飞依据及交接缺口",
        "核查直飞和中转要求、适用批次、已关联证明与交给采购查证的要点。无权核实未关联原件。",
        frozenset({SALES}),
        conditions,
    ),
    Source("rate.total", "本轮最低总成本", "用独立来源清单核实完整可比范围及并列情况。", COST, minimum),
)
