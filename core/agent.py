# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Replaceable proposal port. The caller verifies all business effects."""

from dataclasses import dataclass
import re
from typing import Protocol

from .contracts import Input


@dataclass(frozen=True)
class Skill:
    tool: str
    label: str
    instructions: str
    schema: type[Input]

    @classmethod
    def from_markdown(cls, tool, label, document, schema):
        """Read only the instruction body of the bundled, named skill."""
        opening, header, body = document.partition("\n---\n")
        if not header or not opening.startswith("---\n") or f"name: {tool}" not in opening.splitlines():
            raise ValueError("Skill 名称或文档头不匹配。")
        instructions = re.sub(r"<!--.*?-->", "", body, flags=re.S).strip()
        if not instructions or "<!--" in instructions or "SPDX-" in instructions:
            raise ValueError("Skill 指令正文不可用。")
        return cls(tool, label, instructions, schema)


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
