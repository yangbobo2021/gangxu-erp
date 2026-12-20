# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Explicit contract double, never mounted as a live model."""

import json


class Reply:
    name = "controlled"

    def __init__(self, result):
        self.result = result
        self.calls = 0

    def propose(self, skill, context):
        from core.agent import Answer

        self.calls += 1
        self.last = json.dumps(context, ensure_ascii=False)
        if isinstance(self.result, Exception):
            raise self.result
        return Answer(self.result, {"core": self.name, "model": "fixture", "tokens": 0})
