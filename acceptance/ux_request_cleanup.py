# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Hold a real HTTP read across a requested database cleanup, without sleeps."""

from concurrent.futures import ThreadPoolExecutor
from io import StringIO
from threading import Event
from urllib.request import ProxyHandler, build_opener

from django.core.management import call_command
from django.db import connection, transaction
from django.http import StreamingHttpResponse
from django.test import LiveServerTestCase, override_settings
from django.urls import path

from core.models import Team

entered, release, done = Event(), Event(), Event()


def slow_read(request):
    def stream():
        with transaction.atomic():
            yield Team.objects.get(pk="CHECK").name
            entered.set()
            if not release.wait(8):
                raise RuntimeError("未观察到清理等待")
            yield Team.objects.get(pk="CHECK").name
        done.set()

    return StreamingHttpResponse(stream())


urlpatterns = [path("slow/", slow_read)]


@override_settings(ROOT_URLCONF=__name__)
class ActiveRead(LiveServerTestCase):
    def test_clear_waits_for_live_request_and_releases_the_next_case(self):
        for event in (entered, release, done):
            event.clear()
        self.assertTrue(connection.settings_dict["NAME"].startswith("test_"))
        Team.objects.create(code="CHECK", name="first")

        def read():
            with build_opener(ProxyHandler({})).open(self.live_server_url + "/slow/", timeout=12) as r:
                return r.read()

        class Report(StringIO):
            def write(self, line):
                if "等待页面请求结束" in line:
                    release.set()
                return super().write(line)

        def check_order(execute, sql, params, many, context):
            self.assertTrue(done.is_set(), "测试请求仍在读本例数据，不能开始清库")
            return execute(sql, params, many, context)

        with ThreadPoolExecutor(max_workers=1) as clients:
            reply = clients.submit(read)
            try:
                self.assertTrue(entered.wait(5))
                with connection.execute_wrapper(check_order):
                    call_command("flush", interactive=False, verbosity=0, stdout=Report())
            finally:
                release.set()
            self.assertEqual(reply.result(timeout=6), b"firstfirst")
        self.assertFalse(Team.objects.filter(pk="CHECK").exists())
        Team.objects.create(code="CHECK", name="next")
