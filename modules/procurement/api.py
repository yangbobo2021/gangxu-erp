# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from core.contracts import COST, Column, Topic, allowed
from .domain import assess
from .models import Supplier


def available(a, q, docs):
    allowed(a.role in COST)
    vendors = {v["address"]: v for v in Supplier.objects.filter(team_id=a.team).values()}
    rates = [assess(q, d, vendors.get(d["sender"]), a.at) for d in docs if d["category"] == "supplier"]
    totals = [r["code"] for r in rates]
    for rate in rates:
        if totals.count(rate["code"]) != 1:
            rate["issues"].append("同一报价号有多个版本，需核对当前依据")
            rate["applicable"] = False
    return rates


def rate_fields():
    names = "code supplier link link_version sha received_at subject scope currency per_kg security days lower upper factor valid_before issues applicable terms"
    labels = "方案 供应商 依据 依据版本 指纹 回价时间 主题 服务范围 币种 空运单价 安检费 预计天数 最低计费重 最高计费重 体积系数 截止前有效 待核项 条件匹配 原始条款"
    units = {
        "per_kg": "USD/kg",
        "security": "USD",
        "days": "天",
        "lower": "kg",
        "upper": "kg",
        "factor": "cm³/kg",
    }
    return {k: Column(v, units.get(k, "")) for k, v in zip(names.split(), labels.split(), strict=True)}


def topic(rows):
    return Topic(
        "rates",
        "已有运价",
        "按本票已有回价逐项查适用性，保留不匹配和待核方案。",
        "compare",
        rate_fields(),
        COST,
        rows,
    )
