# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Only active in the test command. A closed browser can leave a live WSGI request."""

from contextlib import contextmanager
from threading import Condition, current_thread

from django.core.handlers.wsgi import WSGIHandler
from django.core.management.base import CommandError
from django.core.signals import request_finished, request_started


class Requests:
    def __init__(self):
        self.changed = Condition()
        self.active = set()
        self.clearing = False
        self.late = False

    def started(self, sender, **kwargs):
        if not isinstance(sender, type) or not issubclass(sender, WSGIHandler):
            return
        with self.changed:
            if self.clearing:
                self.late = True
                raise RuntimeError("清理测试库期间收到新的页面请求")
            self.active.add(current_thread())

    def finished(self, sender, **kwargs):
        if not isinstance(sender, type) or not issubclass(sender, WSGIHandler):
            return
        with self.changed:
            self.active.discard(current_thread())
            self.changed.notify_all()

    @contextmanager
    def before_flush(self, report):
        with self.changed:
            if self.active:
                report(f"等待页面请求结束 · {len(self.active)}")
            if not self.changed.wait_for(lambda: not self.active, timeout=5):
                raise CommandError("页面请求仍未结束，停止清理测试库")
            self.clearing = True
        try:
            yield
        finally:
            with self.changed:
                self.clearing = False
                late, self.late = self.late, False
        if late:
            raise CommandError("清理测试库期间有新请求，不能确认用例隔离")


@contextmanager
def track_requests():
    requests = Requests()
    # LiveServer also routes business requests through WSGI subclasses. Ignore the test client.
    request_started.connect(requests.started)
    request_finished.connect(requests.finished)
    try:
        yield requests
    finally:
        request_started.disconnect(requests.started)
        request_finished.disconnect(requests.finished)
