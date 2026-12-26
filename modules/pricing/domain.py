# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Customer-facing copy is generated from a positive list of fields."""

from decimal import Decimal

from core.contracts import iso


def customer_text(q, r, sale, until):
    ready = q["ready_at"][:16].replace("T", " ")
    cutoff = iso(until)[:16].replace("T", " ")
    if q["transfer_policy"] == "no_transfer":
        routing = "本报价以全程禁止中转为条件，舱位与订舱均未确认。"
    elif r["transfer"] == "需要中转":
        routing = "直达优先。本方案需要中转，路线须经您确认后方可采用。"
    elif r["transfer"] == "全程直飞有据":
        routing = "直达优先。本方案按直飞条件报价，舱位与订舱均未确认。"
    else:
        routing = "直达优先，是否中转待核。实际路径须另行确认。"
    return (
        f"空运出口报价草稿 · 仅供内部校对\n"
        f"致{q['customer']}{q['contact']}　客户参考 {q['reference']}\n"
        f"上海浦东 PVG → 法兰克福 FRA，机场到机场。{q['cargo']} {q['boxes']} 箱，"
        f"毛重 {q['gross_kg']} kg，体积 {q['volume_cbm']} m³，计费重 {r['chargeable']} kg。\n"
        f"本次报价总额 USD {sale}，含空运及约定安检。未含提货、进出口手续、税费、目的地杂费、派送、保险及仓储。\n"
        f"{routing}预计运输 {r['days']} 天，具体航班、路径、舱位及实际时效另以有效确认记录为准。"
        f"货好时间 {ready}，上海时间。\n"
        f"本稿拟在 {cutoff} 前有效，上海时间。付款条件待核。重量、尺寸、时间或服务变更需重新核价。"
        f"联系人{q['owner']}。"
    )


def snapshot(a, q, party, offer, p, previous):
    sale = f"{p.sale:.2f}"
    cost = Decimal(offer["cost"])
    profit = p.sale - cost
    current = dict(
        reference=q["reference"],
        client=q["customer_code"],
        owner=q["owner"],
        prepared_by=a.name,
        payer=party["payer"],
        agreement=party["agreement"],
        version_basis=q["basis"],
        created=iso(a.at),
        gross_kg=q["gross_kg"],
        volume_cbm=q["volume_cbm"],
        currency="USD",
        code=offer["code"],
        days=offer["days"],
        binding=offer["binding"],
        transfer_policy=q["transfer_policy"],
        requirement=q["checks"]["preference"]["link"],
        transfer=offer["transfer"],
        transfer_sources=offer["transfer_sources"],
        source_sha=offer["sha"],
        link_version=offer["link_version"],
        check_version=offer["check_version"],
        rate_until=offer["valid_before"],
        valid_before=iso(p.valid_before),
        chargeable=offer["chargeable"],
        per_kg=offer["per_kg"],
        freight=offer["freight"],
        security=offer["security"],
        cost=offer["cost"],
        sale=sale,
        profit=f"{profit:.2f}",
        margin_pct=f"{profit * 100 / p.sale:.2f}",
        pending=["付款条件", "舱位与航班", "正式政策和审批"],
        customer_text=customer_text(q, offer, sale, p.valid_before),
    )
    delta = {}
    if previous:
        for key in ("gross_kg", "chargeable", "cost", "sale", "profit"):
            delta[key] = str(Decimal(current[key]) - Decimal(previous[key]))
    return current | {"delta": delta}


def trial(cost, sale, previous=None):
    """Two independent comparisons: change of price now vs change since the prior draft."""
    if sale in (None, "") or cost is None:
        return None
    profit = Decimal(sale) - Decimal(cost)
    result = dict(sale=f"{Decimal(sale):.2f}", profit=f"{profit:.2f}", vs_sale=None, vs_prior=None)
    if previous:
        result.update(
            vs_sale=f"{Decimal(sale) - Decimal(previous['sale']):.2f}",
            vs_prior=f"{profit - Decimal(previous['profit']):.2f}",
        )
    return result
