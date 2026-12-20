# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Actual browser actions against Django's live HTTP server and the same isolated PostgreSQL."""

import os
from concurrent.futures import ThreadPoolExecutor
from django.db import connections
import secrets
from pathlib import Path

from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from playwright.sync_api import expect, sync_playwright

from dev.scenario import ROSTER, seed


class Browser(StaticLiveServerTestCase):
    host = "127.0.0.1"

    def db(self, call):
        def run():
            try:
                return call()
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=1) as thread:
            return thread.submit(run).result()

    def setUp(self):
        self.pins = {key: secrets.token_urlsafe(8) for key in ROSTER}
        self.people = seed(self.pins)
        self.pw = sync_playwright().start()
        self.addCleanup(self.pw.stop)
        self.browser = self.pw.chromium.launch(
            channel="chrome" if Path("/Applications/Google Chrome.app").exists() else None
        )
        self.addCleanup(self.browser.close)
        self.errors = []
        self.p = self.new_page()
        self.addCleanup(self.assert_clean)

    def new_page(self, width=1400, height=920):
        page = self.browser.new_page(
            viewport={"width": width, "height": height}, locale="zh-CN", timezone_id="Asia/Shanghai"
        )
        self.addCleanup(page.context.close)
        page.set_default_timeout(5000)
        page.on("pageerror", lambda err: self.errors.append(str(err)))
        return page

    def assert_clean(self):
        self.assertEqual(self.errors, [])

    def login(self, key, page=None):
        p = page or self.p
        p.goto(self.live_server_url)
        p.get_by_label("账号", exact=True).fill(key)
        p.get_by_label("口令", exact=True).fill(self.pins[key])
        self.button("进入港序", p)
        expect(p.locator(".profile")).to_contain_text(ROSTER[key][0])

    def button(self, label, page=None):
        (page or self.p).get_by_role("button", name=label, exact=True).click()

    def confirm(self, page=None):
        p = page or self.p
        self.button("预览变化", p)
        self.button("确认办理", p)
        expect(p.locator("dialog")).not_to_be_visible()

    def shot(self, name, page=None):
        p = page or self.p
        self.assertTrue(p.evaluate("document.documentElement.scrollWidth<=innerWidth"), name)
        if directory := os.environ.get("GX_SHOTS"):
            p.screenshot(path=Path(directory) / f"{name}.png", full_page=True)
