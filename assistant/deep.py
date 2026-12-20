# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Swappable, one-proposal adapter. No file, terminal, browser, DB or subagent tools."""

import json

from pydantic import ValidationError

from core.agent import Answer, RejectedProposal, Unavailable


class Deep:
    name = "deepagents"

    def __init__(self, provider):
        self.provider = provider

    def propose(self, skill, context):
        from deepagents import create_deep_agent
        from deepagents.backends import StateBackend
        from langchain.agents.middleware import wrap_model_call, wrap_tool_call
        from langchain_core.messages import SystemMessage
        from langchain_core.tools import StructuredTool
        from langsmith import tracing_context

        calls = []
        offered = False

        @wrap_model_call
        def restrict(request, handler):
            nonlocal offered
            if offered:
                raise Unavailable("提议轮次超限，已停止。")
            offered = True
            exposed = [t for t in request.tools if t.name == skill.tool]
            if len(exposed) != 1:
                raise Unavailable("工具范围不正确。")
            return handler(
                request.override(tools=exposed, system_message=SystemMessage(content=skill.instructions))
            )

        @wrap_tool_call
        def allow_one(call, handler):
            if call.tool_call["name"] != skill.tool or calls:
                raise Unavailable("未授权的工具或额外调用。")
            calls.append(call.tool_call["args"])
            return handler(call)

        def propose(**kwargs):
            return "proposal only"

        proposal = StructuredTool.from_function(
            propose,
            name=skill.tool,
            description=skill.label,
            args_schema=skill.schema,
            return_direct=True,
        )
        user = json.dumps(context, ensure_ascii=False, separators=(",", ":"))
        with tracing_context(enabled=False), self.provider.open(skill, context) as (model, stats):
            core = create_deep_agent(
                model=model, backend=StateBackend(), tools=[proposal], middleware=[restrict, allow_one]
            )
            try:
                response = core.invoke({"messages": [("user", user)]}, {"recursion_limit": 6})
            except ValidationError as error:
                raise RejectedProposal(error, dict(stats, core=self.name)) from None
        emitted = [
            call
            for message in response["messages"]
            if message.type == "ai"
            for call in message.tool_calls
        ]
        if (
            len(calls) != 1
            or len(emitted) != 1
            or emitted[0]["name"] != skill.tool
            or emitted[0]["args"] != calls[0]
        ):
            raise Unavailable("未取得唯一且匹配的工具提议。")
        try:
            verified = skill.schema.model_validate(calls[0])
        except ValidationError as error:
            raise RejectedProposal(error, dict(stats, core=self.name)) from None
        return Answer(verified.model_dump(mode="json"), dict(stats, core=self.name))
