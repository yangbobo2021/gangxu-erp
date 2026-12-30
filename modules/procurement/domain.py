# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Supported archived USD rate format only. Missing evidence is not a zero price."""

from datetime import datetime
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
import re

from core.contracts import SHANGHAI, iso


def _pick(body, pattern):
    m = re.search(pattern, body, re.I)
    return m.group(1) if m else None


def _date(value, with_time=False):
    if value:
        try:
            fmt = "%d %b %Y" + (" %H:%M" if with_time else "")
            return datetime.strptime(value, fmt).replace(tzinfo=SHANGHAI)
        except ValueError:
            pass
    return None


def ordinary(q):
    return q["cargo"] in {"纸质笔记本", "普通纸质笔记本"}


def assess(q, d, vendor, at):
    body = d["body"]
    code = _pick(d["subject"], r"^([A-Z]+-\d+)\b")
    issues = []
    if not vendor or not vendor["active"] or not code or not code.startswith(vendor["code"] + "-"):
        issues.append("待核供应商及报价号")
    if vendor and vendor["customer"] and vendor["customer"] != q["customer_code"]:
        issues.append("客户不适用")
    scope = (
        "机场到机场"
        if "airport to airport" in body.lower()
        else ("送仓" if "warehouse" in body.lower() else None)
    )
    if q["service"] != scope:
        issues.append("服务范围不同" if scope else "服务范围待核")
    route = re.search(r"([A-Z]{3}) to ([A-Z]{3})\b", body)
    if not route or "-".join(route.groups()) != q["route"]:
        issues.append("路线不匹配或未核")
    if "ordinary paper cargo" not in body or not ordinary(q):
        issues.append("货类不匹配或未核")
    ready = _date(_pick(body, r"ready on (\d{1,2} [A-Za-z]{3} \d{4})"))
    if not ready or ready.date() != datetime.fromisoformat(q["ready_at"]).astimezone(SHANGHAI).date():
        issues.append("货好日不符或未核")
    expiry = _date(_pick(body, r"before (\d{1,2} [A-Za-z]{3} \d{4} \d\d:\d\d) Shanghai time"), True)
    if not expiry or at >= expiry:
        issues.append("回价过期" if expiry else "有效期未核")
    per = _pick(body, r"\bUSD ([0-9]+(?:\.[0-9]{1,4})?) per chargeable kg")
    security = _pick(body, r"security fee of USD ([0-9]+(?:\.[0-9]{1,2})?) per shipment")
    days = _pick(body, r"estimated transit (\d+) days?")
    bounds = re.search(r"weight range (\d+) to (\d+) kg", body, re.I)
    factor = _pick(body, r"use (\d+) cm3 per kg")
    if per is None:
        issues.append("缺空运单价")
    if security is None:
        issues.append("缺安检费")
    if not bounds or factor != "6000" or "round the higher figure up" not in body:
        issues.append("重量档或取整待核")
    if not days:
        issues.append("时效待核")
    if "No other charges within this airport service" not in body:
        issues.append("费用范围待核")
    return dict(
        code=code or d["filename"],
        supplier=vendor["name"] if vendor else "待核",
        link=d["id"],
        link_version=d["version"],
        sha=d["sha"],
        received_at=d["received_at"],
        subject=d["subject"],
        scope=scope,
        currency="USD" if "USD" in body else None,
        per_kg=per,
        security=security,
        days=int(days) if days else None,
        lower=int(bounds[1]) if bounds else None,
        upper=int(bounds[2]) if bounds else None,
        factor=int(factor) if factor else None,
        valid_before=iso(expiry),
        issues=issues,
        applicable=not issues,
        terms=body,
    )


def weight_basis(gross, volume, factor):
    volume_kg = Decimal(volume) * 1_000_000 / Decimal(factor)
    weight = int(max(Decimal(gross), volume_kg).to_integral_value(rounding=ROUND_CEILING))
    return volume_kg, weight


def cost(gross, volume, factor, price, security):
    _, weight = weight_basis(gross, volume, factor)
    freight = (Decimal(price) * weight).quantize(Decimal("0.01"), ROUND_HALF_UP)
    return weight, freight, freight + Decimal(security)


def calculate(q, party, rate):
    reasons = rate["issues"].copy()
    kg = freight = total = None
    if rate["applicable"]:
        kg, net, gross = cost(
            q["gross_kg"], q["volume_cbm"], rate["factor"], rate["per_kg"], rate["security"]
        )
        if kg < rate["lower"] or kg > rate["upper"]:
            reasons.append("计费重超出适用区间")
        elif Decimal(rate["per_kg"]) <= 0:
            reasons.append("空运单价待核")
        else:
            freight, total = f"{net:.2f}", f"{gross:.2f}"
    if q["holds"] or q["missing"]:
        kg = freight = total = None
    if q["holds"]:
        reasons.append("客户补件待核")
    if q["missing"]:
        reasons.append("货物或服务要求待核")
    if any(item.get("amendment") for item in q["checks"].values()) and (
        "amend" not in party["roles"] or not party.get("amendments_valid", False)
    ):
        reasons.append("客户更改授权待复核")
    if not party["confirmed"]:
        reasons.append("客户或付款方待核")
    return rate | {
        "issues": reasons,
        "eligible": not reasons,
        "chargeable": kg,
        "freight": freight,
        "cost": total,
    }
