# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Two small model tools. Business sources and action rules remain in their modules."""

from pathlib import Path
from typing import Literal
from pydantic import Field
from core.agent import Skill
from core.contracts import Input


class Direction(Input):
    intent: Literal["inspect", "request", "remember", "filter", "private", "clarify"]
    person: str = Field(default="", max_length=60, description="经办同事姓名，未指定则空")
    span: str = Field(default="", max_length=240, description="原话摘录，长期方法必须提供")
    codes: list[str] = Field(default_factory=list, max_length=12, description="明确指定的完整报价号")
    sources: list[str] = Field(default_factory=list, max_length=2, description="需要查证的来源键")


class Conclusion(Input):
    conclusion: Literal["verified", "gap", "unknown"] = Field(
        description="所引证据本身的核查状态。另需人工操作不改变已核实的判断。"
    )
    citations: list[str] = Field(min_length=1, max_length=2)
    focus: str = Field(default="", max_length=60, description="重点报价号，没有则空串")
    alternative: str = Field(
        default="", max_length=60, description="有意义的对照报价号。仅比较多份回价时提供。"
    )


def skill(step):
    folder, name, label, schema = (
        ("conclude", "prepare_result", "整理查证结果和交接重点", Conclusion)
        if step
        else ("prepare", "prepare_task", "理解委托并选择所需依据", Direction)
    )
    path = Path(__file__).parent / "skills" / folder / "SKILL.md"
    return Skill.from_markdown(name, label, path.read_text(), schema)
