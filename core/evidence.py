# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""A module reads authorized facts. An observation is never a command or a model assertion."""

from dataclasses import dataclass
from typing import Callable
from .contracts import require


@dataclass(frozen=True)
class Source:
    key: str
    title: str
    meaning: str
    roles: frozenset[str]
    read: Callable
    version: int = 1

    def describe(self):
        return dict(title=self.title, meaning=self.meaning, version=self.version)

    def inspect(self, context):
        result = self.read(context)
        require(
            isinstance(result, Finding)
            and result.state in ("verified", "gap", "unknown")
            and (result.state != "verified" or result.origins)
            and result.summary,
            "缺少有效的结论或出处。",
        )
        return dict(
            source=self.key,
            version=self.version,
            title=self.title,
            state=result.state,
            summary=result.summary,
            value=result.value,
            origins=list(result.origins),
        )


@dataclass(frozen=True)
class Finding:
    state: str
    summary: str
    value: dict
    origins: tuple = ()
