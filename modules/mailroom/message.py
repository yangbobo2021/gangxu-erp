# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Decode the offline batch. Never render HTML, follow a link or run an attachment."""

import re
from email import policy
from email.parser import BytesHeaderParser, BytesParser
from hashlib import sha256
from io import BytesIO

from pypdf import PdfReader

from core.contracts import require


def digest(raw):
    return sha256(raw).hexdigest()


def headers(raw, internal_domain, rate_mailbox):
    msg = BytesParser(policy=policy.default).parsebytes(raw)
    sender = msg["From"].addresses[0]
    embedded = next(
        (a.get_content() for a in msg.iter_attachments() if a.get_content_type() == "message/rfc822"),
        None,
    )
    category = "client"
    if any(address.addr_spec == rate_mailbox for address in msg["To"].addresses):
        category = "supplier"
    elif embedded:
        category = "forward"
    elif msg["Auto-Submitted"] and msg["Auto-Submitted"] != "no":
        category = "auto"
    elif sender.domain == internal_domain:
        category = "reply"
    return msg, dict(
        mime_id=str(msg["Message-ID"]),
        root=str((embedded or msg)["Message-ID"]),
        category=category,
        received_at=msg["Date"].datetime,
        subject=str(msg["Subject"]),
        sender=sender.addr_spec,
    )


def thread(raw):
    """Use the MIME parent only, never a subject match or a forwarded message."""
    msg = BytesHeaderParser(policy=policy.default).parsebytes(raw)
    parent = msg.get_all("In-Reply-To", [])
    chain = msg.get_all("References", [])
    if len(parent) != 1 or len(chain) > 1:
        return None, bool(parent or chain)
    value = str(parent[0]).strip()
    if not re.fullmatch(r"<[^<>\s]+@[^<>\s]+>", value):
        return None, True
    if chain and str(chain[0]).split()[-1:] != [value]:
        return None, True
    return value, False


def extract(msg):
    body = msg.get_body(("plain",)).get_content().strip()
    parts = []
    for n, item in enumerate(msg.iter_attachments(), 1):
        mime = item.get_content_type()
        if mime == "message/rfc822":
            nested = item.get_content()
            raw = nested.as_bytes(policy=policy.SMTP)
            text = nested.get_body(("plain",)).get_content().strip()
        else:
            raw = item.get_payload(decode=True)
            text = ""
            if mime == "application/pdf":
                pages = PdfReader(BytesIO(raw)).pages
                require(len(pages) <= 10, "演练附件页数超限。")
                text = "\f".join(page.extract_text() for page in pages)
        parts.append(
            dict(
                position=n,
                filename=item.get_filename() or f"part-{n}",
                sha=digest(raw),
                mime=mime,
                raw=raw,
                text=text,
            )
        )
    return body, parts
