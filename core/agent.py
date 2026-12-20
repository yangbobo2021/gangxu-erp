# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Replaceable proposal port. The caller verifies all business effects."""

from dataclasses import dataclass
from typing import Protocol

from .contracts import Input


@dataclass(frozen=True)
class Skill:
    tool: str
    label: str
    instructions: str
    schema: type[Input]


@dataclass(frozen=True)
class Answer:
    data: dict
    invocation: dict


class AgentCore(Protocol):
    name: str

    def propose(self, skill: Skill, context: dict) -> Answer: ...


class Unavailable(Exception):
    pass


class Offline:
    name = "off"

    def propose(self, skill, context):
        raise Unavailable("模型未启用，请继续手工核对。")
