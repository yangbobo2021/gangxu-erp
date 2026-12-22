# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Shared value objects. No ORM, web or model SDK dependency."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

SHANGHAI = ZoneInfo("Asia/Shanghai")
DUTY, SALES, BUY, OPS, FINANCE, LEAD = "duty", "sales", "buy", "ops", "finance", "lead"
FOLLOW = frozenset((DUTY, SALES, LEAD))
READ = FOLLOW | {BUY, OPS}
COST = frozenset((SALES, BUY, LEAD))
PROCURE = frozenset((BUY, LEAD))
SELL = frozenset((SALES, LEAD))
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]
Code = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z0-9_-]{1,48}$")]
Version = Annotated[int, Field(strict=True, ge=1)]
When = AwareDatetime


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class Edit(Input):
    id: UUID
    version: Version
    reason: Text


class Problem(Exception):
    def __init__(self, message="记录不可用", status=409, code="conflict"):
        self.message, self.status, self.code = message, status, code
        super().__init__(message)


def require(condition, message="业务依据已变化，请刷新后重新核对。"):
    if not condition:
        raise Problem(message)


def allowed(condition):
    if not condition:
        raise Problem("此身份无权办理。", 403, "denied")


def found(value):
    if value is None:
        raise Problem("没有可访问的记录。", 404, "unavailable")
    return value


def iso(at):
    return at.astimezone(SHANGHAI).isoformat() if at else None


@dataclass(frozen=True)
class Actor:
    team: str
    id: int
    role: str
    name: str
    at: datetime
    authority: int = 1


@dataclass(frozen=True)
class Change:
    kind: str
    object: str
    version: int
    before: dict
    after: dict
    source: str
    reason: str
    occurred: datetime | None = None


@dataclass(frozen=True)
class Plan:
    title: str
    impact: dict
    apply: Callable[[], list[Change]]


@dataclass(frozen=True)
class Action:
    name: str
    title: str
    roles: frozenset[str]
    input: type[Input]
    prepare: Callable[[Actor, Any], Plan]
    rule: str


@dataclass(frozen=True)
class Column:
    label: str
    unit: str = ""
    roles: frozenset[str] | None = None


@dataclass(frozen=True)
class Topic:
    name: str
    title: str
    meaning: str
    view: str
    fields: dict[str, Column]
    roles: frozenset[str]
    rows: Callable
    actions: tuple[str, ...] = ()
