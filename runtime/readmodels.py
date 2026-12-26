# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Join module outputs by public IDs. No imports of another module's tables."""

from core.contracts import require
from modules.inquiry import api as inquiry
from modules.procurement import api as procurement
from modules.mailroom import api as mail
from modules.parties import api as parties


def messages(a, pk):
    require(pk, "请指定一笔询价。")
    reference = inquiry.read(a, pk)["reference"]
    docs = mail.rows(a, pk)
    return with_notices(reference, docs)


def with_notices(reference, docs):
    return [doc | {"thread_notice": inquiry.thread_notice(reference, doc)} for doc in docs]


def party(a, pk):
    require(pk, "请先指定询价。")
    return [parties.state(a, inquiry.read(a, pk), mail.rows(a, pk))]


def verify_identity(a, p):
    return parties.confirm(a, p, inquiry.read(a, p.inquiry), mail.rows(a, p.inquiry))


def rates(a, pk):
    require(pk, "请先指定询价。")
    return procurement.available(a, inquiry.read(a, pk), mail.rows(a, pk))
