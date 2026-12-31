# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Stateless coordination. Hosts verify identity, persist transitions and supply current proofs."""

from dataclasses import dataclass
from datetime import datetime


class Refused(ValueError):
    """The caller must refresh the assignment or hand it back."""


@dataclass(frozen=True)
class Assignment:
    owner: int
    pending: int | None
    state: str
    due: datetime | None = None

    def __post_init__(self):
        if (
            not self.owner
            or (self.state == "offered") != bool(self.pending)
            or self.owner == self.pending
        ):
            raise Refused("请核对当前负责人和接手人。")

    def move(self, event, actor, principal, now, *, valid=True, proven=False):
        """principal is today's accountable party, never inferred from a historic invitation."""
        if not principal or self.state not in ("offered", "accepted"):
            raise Refused("本次交办已结束或主责需要重新核实。")
        expected = principal if event == "recall" else self.pending or self.owner
        if actor != expected:
            raise Refused("请由当前有权办理人处理。")
        if (
            event == "recall"
            or (self.pending and event == "decline")
            or (not self.pending and event == "release")
        ):
            return Assignment(principal, None, "returned", self.due)
        if not valid or (self.due is not None and now >= self.due):
            raise Refused("依据、资格或时限已经变化，请退回主责重新核对。")
        if event == "accept" and self.pending:
            return Assignment(actor, None, "accepted", self.due)
        if event == "finish" and not self.pending and proven:
            return Assignment(actor, None, "done", self.due)
        raise Refused("请先接手并交齐本次需要的有效结果。")


@dataclass(frozen=True)
class Bounds:
    """Immutable, versioned references. Only the specialist can validate a contribution."""

    effect: str
    permitted: frozenset[str]
    required: frozenset[str]
    exactly_one: bool = False

    def __post_init__(self):
        if not self.effect or self.required - self.permitted or not all(self.permitted):
            raise Refused("请核实本次允许对象和交付要求。")

    @classmethod
    def all(cls, effect, refs):
        items = frozenset(refs)
        return cls(effect, items, items)

    def permits(self, effect, ref):
        return self.effect == effect and ref in self.permitted

    def complete(self, confirmed):
        rows = tuple(confirmed)
        got = frozenset(rows)
        return (
            bool(got)
            and len(rows) == len(got)
            and self.required <= got <= self.permitted
            and (not self.exactly_one or len(got) == 1)
        )


def choose(eligible, *, preferred=(), explicit=None, unknown=False):
    """The host applies company restrictions before presenting candidates."""
    if unknown:
        return None
    if explicit is not None:
        return explicit if explicit in eligible else None
    people = set(preferred or eligible)
    if len(people) != 1 or not people <= set(eligible):
        return None
    return next(iter(people))
