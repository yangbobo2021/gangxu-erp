# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Start the documented entry in a separate foreground group. Keep practice logins out of reports."""

import json
import os
import re
import signal
import socket
import subprocess
import tempfile
import time
from http.client import HTTPConnection
from pathlib import Path

from django.test import SimpleTestCase


class Practice(SimpleTestCase):
    def verify_cleanup(self, output):
        output.seek(0)
        lines = output.read().decode()
        started = re.findall(r"^PostgreSQL · isolated (.+)$", lines, re.M)
        removed = re.findall(r"^PostgreSQL · removed (.+)$", lines, re.M)
        self.assertEqual(len(started), 1)
        self.assertEqual(removed, started)
        self.assertFalse(Path(started[0]).exists())

    def test_terminal_interrupt(self):
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            address = reservation.getsockname()
        with tempfile.TemporaryFile() as output:
            server = subprocess.Popen(
                ["./practice", str(address[1]), "empty"],
                start_new_session=True,
                stdout=output,
                stderr=subprocess.DEVNULL,
            )
            try:
                until = time.monotonic() + 45
                while server.poll() is None and time.monotonic() < until:
                    client = HTTPConnection(*address, timeout=3)
                    try:
                        client.request("GET", "/ready/")
                        self.assertEqual(
                            json.load(client.getresponse()), {"stage": "R0", "channel": "offline"}
                        )
                        break
                    except ConnectionRefusedError:
                        time.sleep(0.05)
                    finally:
                        client.close()
                else:
                    self.fail("本次演练未就绪")
                os.killpg(server.pid, signal.SIGINT)
                self.assertEqual(server.wait(timeout=20), 0)
            finally:
                if server.poll() is None:
                    server.terminate()
                    server.wait(timeout=20)
            with socket.socket() as probe:
                self.assertNotEqual(probe.connect_ex(address), 0)
            self.verify_cleanup(output)

    def test_busy_port(self):
        with socket.socket() as owner, tempfile.TemporaryFile() as output:
            owner.bind(("127.0.0.1", 0))
            owner.listen()
            address = owner.getsockname()
            result = subprocess.run(
                ["./practice", str(address[1]), "empty"],
                stdout=output,
                stderr=subprocess.DEVNULL,
                timeout=45,
            )
            self.assertNotEqual(result.returncode, 0)
            self.verify_cleanup(output)
            with socket.create_connection(address, timeout=2) as connection:
                self.assertEqual(connection.getpeername(), address)
