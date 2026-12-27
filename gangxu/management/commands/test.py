# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Give Django's test command a request lifetime shared with test database cleanup."""

from django.core.management.commands.test import Command as DjangoTest

from .flush import test_requests


class Command(DjangoTest):
    def handle(self, *test_labels, **options):
        from acceptance.live_requests import track_requests

        with track_requests() as requests:
            token = test_requests.set(requests)
            try:
                return super().handle(*test_labels, **options)
            finally:
                test_requests.reset(token)
