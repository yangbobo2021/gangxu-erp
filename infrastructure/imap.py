# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""One pinned, loopback-only IMAPS inbox for the authorized synthetic exercise."""

from contextlib import contextmanager, suppress
from datetime import datetime
from imaplib import IMAP4, IMAP4_SSL
import json
from pathlib import Path
import re
import ssl


def configuration(filename):
    path = Path(filename).resolve(strict=True)
    if Path.cwd().resolve() in path.parents or path.stat().st_mode & 0o077:
        raise PermissionError("隔离配置须在仓库外，仅本机当前用户可读。")
    config = json.loads(path.read_text())
    if config.get("scope") != "synthetic-read-only" or config["folder"] != "INBOX":
        raise PermissionError("未授权的收件范围。")
    return config


def _ok(result):
    status, data = result
    if status != "OK" or not data or data[0] is None:
        raise OSError("邮件服务未能提供完整的读取依据。")
    return data


class Folder:
    def __init__(self, client):
        self._client = client

    def inventory(self):
        client = self._client
        rights = _ok(client.myrights("INBOX"))[0].split()[-1].strip(b'"')
        if set(rights) != set(b"lr"):
            raise PermissionError("只允许查看和读取。")
        _ok(client.select("INBOX", readonly=True))
        epoch = client.response("UIDVALIDITY")[1][0]
        if not epoch or not epoch.isdigit():
            raise OSError("无法核实邮箱代次。")
        uids = _ok(client.uid("SEARCH", None, "ALL"))[0].split()
        if not all(k.isdigit() for k in uids):
            raise OSError("邮箱清单不完整。")
        return epoch.decode(), [k.decode() for k in uids]

    def fetch(self, uid):
        data = _ok(self._client.uid("FETCH", uid, "(UID INTERNALDATE RFC822.SIZE)"))
        marker = rb"\bUID " + uid.encode() + rb"\b"
        header = next((r for r in data if isinstance(r, bytes) and re.search(marker, r)), b"")
        dt = re.search(rb'INTERNALDATE "([^"]+)"', header)
        size = re.search(rb"RFC822.SIZE (\d+)", header)
        if not dt or not size or not 0 < int(size[1]) <= 2_000_000:
            raise OSError("到件时间或大小待核，保留缺口。")
        arrived = datetime.strptime(dt[1].decode().strip(), "%d-%b-%Y %H:%M:%S %z")
        parts = _ok(self._client.uid("FETCH", uid, "(UID BODY.PEEK[])"))
        for part in parts:
            if isinstance(part, tuple) and re.search(marker, part[0]) and len(part[1]) == int(size[1]):
                return arrived, part[1]
        raise OSError("原件不完整。")


@contextmanager
def connect(config):
    ctx = ssl.create_default_context(cafile=config["ca"])
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    client = IMAP4_SSL("127.0.0.1", port=int(config["port"]), ssl_context=ctx, timeout=12)
    try:
        try:
            client.login(config["login"], config["password"])
        except IMAP4.abort as exc:
            raise OSError("邮件服务断开。") from exc
        except IMAP4.error:
            raise PermissionError("请重新核实测试收件授权。") from None
        yield Folder(client)
    except IMAP4.error as exc:
        raise OSError("无法读取收件箱。") from exc
    finally:
        with suppress(OSError, IMAP4.error):
            client.logout()
