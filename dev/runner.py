# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Report actual suite membership and completed tests outside the source tree."""

import json
import os
import unittest
from pathlib import Path
from django.test.runner import DiscoverRunner, iter_test_cases


class Result(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.started = []
        self.passed = []

    def startTest(self, test):
        self.started.append(test.id())
        super().startTest(test)

    def addSuccess(self, test):
        self.passed.append(test.id())
        super().addSuccess(test)


class Recorded(DiscoverRunner):
    def get_test_runner_kwargs(self):
        return super().get_test_runner_kwargs() | {"resultclass": Result}

    def run_suite(self, suite, **kwargs):
        collected = [t.id() for t in iter_test_cases(suite)]
        r = super().run_suite(suite, **kwargs)
        report = {
            "collected": collected,
            "started": r.started,
            "passed": r.passed,
            "skipped": [t.id() for t, _ in r.skipped],
            "errors": len(r.errors),
            "failures": len(r.failures),
        }
        Path(os.environ["GX_COLLECTION"]).write_text(json.dumps(report, indent=2))
        return r
