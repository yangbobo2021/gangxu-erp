# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""One authorized snapshot per page load, including permissions and pending work."""

from uuid import UUID

from core.contracts import Input, READ
from . import assistance, cowork, operations


class Load(Input):
    inquiry: UUID | None = None


def page(a, body):
    req = Load.model_validate(body)
    me = operations.identity(a)
    rows = operations.query(a, {"topic": "inquiry"})["rows"] if a.role in READ else []
    current = next((r for r in rows if r["id"] == str(req.inquiry)), None)
    response = {
        "me": me,
        "catalog": operations.catalog(a, {}),
        "rows": rows,
        "q": current,
        "events": [],
        "party": None,
        "docs": [],
        "extractions": {},
        "rates": [],
        "drafts": [],
        "desk": None,
    }
    if current:
        uid = current["id"]
        facts, basis = cowork.snapshot(a, uid)
        response["desk"] = cowork.state(a, uid, basis) | {"records": cowork.history(a, uid, basis)}
        response["events"] = operations.events(a, {"kind": "inquiry", "object": uid})["events"]
        for key in ("docs", "rates", "drafts"):
            response[key] = facts[key]
        if "party.confirm" in me["actions"]:
            response["party"] = operations.query(a, {"topic": "party", "object": uid})["rows"][0]
        if "extract" in me["skills"]:
            response["extractions"] = assistance.extractions(a, {"inquiry": uid})["records"]
    return response
