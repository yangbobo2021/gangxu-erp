# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Leave ordinary flush unchanged. Under the test command, protect the whole flush."""

from contextvars import ContextVar

from django.core.management.commands.flush import Command as DjangoFlush

test_requests = ContextVar("test_requests", default=None)


class Command(DjangoFlush):
    def handle(self, **options):
        requests = test_requests.get()
        if requests is None:
            return super().handle(**options)
        with requests.before_flush(self.stdout.write):
            return super().handle(**options)
