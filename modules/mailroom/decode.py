# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Bounded reading of fictional RFC822 originals. No links, macros, remote images or formulas."""

from email import policy
from email.parser import BytesParser
from io import BytesIO
import re
from zipfile import ZipFile

from openpyxl import load_workbook
from PIL import Image
from pypdf import PdfReader

from .message import digest
from . import custody

MAX_MESSAGE = 2_000_000
POD = re.compile(r"签收|送达凭证|proof of delivery|\bPOD\b", re.I)
QUOTED = re.compile(
    r"^\s*(?:[>＞]|-{2,}\s*(?:Original Message|原始邮件|转发|Forwarded)|On .+ wrote:|"
    r"在\s*\d{4}.+写道[：:]|发件人[：:]|From:)",
    re.I | re.M,
)
FORWARD = re.compile(
    r"(?:(?:FYI|转发|转寄|供参阅|供参考|请查收|见附件|仅转发|请参阅|供阅|转供参考|"
    r"转发原邮件|同上|无新增要求|原信转发|仅供参考|再次转发|请见原信)[\s，,。！!.：:；;]*)*",
    re.I,
)


def clean(value, size=40_000):
    return str(value or "").replace("\x00", "�").encode("utf8", "replace").decode()[:size].strip()


def current(body):
    return QUOTED.split(body, maxsplit=1)[0].strip()


def _sheet(raw):
    with ZipFile(BytesIO(raw)) as archive:
        if len(archive.infolist()) > 100 or sum(f.file_size for f in archive.infolist()) > 6_000_000:
            raise ValueError
    book = load_workbook(BytesIO(raw), read_only=True, data_only=False, keep_links=False)
    try:
        cells = []
        if len(book.worksheets) > 8:
            raise ValueError
        for sheet in book:
            if not sheet.max_row or sheet.max_row > 500 or not sheet.max_column or sheet.max_column > 60:
                raise ValueError
            for row in sheet.rows:
                for cell in row:
                    if cell.value is None:
                        continue
                    if cell.data_type == "f" or len(cells) >= 400 or len(str(cell.value)) > 500:
                        raise ValueError
                    cells.append((f"{sheet.title}!{cell.coordinate}", str(cell.value)))
        return cells
    finally:
        book.close()


def _anchors(raw, mime, name):
    if mime == "application/pdf" or name.lower().endswith(".pdf"):
        pdf = PdfReader(BytesIO(raw), strict=True)
        if pdf.is_encrypted or not 0 < len(pdf.pages) <= 10:
            raise ValueError
        return [(f"第 {i} 页", page.extract_text()) for i, page in enumerate(pdf.pages, 1)]
    if mime.endswith("spreadsheetml.sheet") or name.lower().endswith(".xlsx"):
        return _sheet(raw)
    if mime in {"image/png", "image/jpeg"}:
        with Image.open(BytesIO(raw)) as photo:
            if photo.format not in {"JPEG", "PNG"} or photo.width * photo.height > 6_000_000:
                raise ValueError
            photo.verify()
        return [("原图", "")]
    if mime == "text/plain":
        return [("原文", raw.decode("utf-8-sig"))]
    raise ValueError


def _addr(msg):
    if len(msg.get_all("From", [])) == 1:
        field = msg["From"]
        if not field.defects and len(field.addresses) == 1:
            address = field.addresses[0].addr_spec
            if len(address) <= 254 and "@" in address:
                return address.casefold()
    return ""


def _parse(raw, depth=0):
    msg = BytesParser(policy=policy.default).parsebytes(raw)
    body = msg.get_body(("plain",))
    text = body.get_content() if body else ""
    sender = _addr(msg)
    subject = clean(msg["Subject"], 320)
    mime_id = clean(msg["Message-ID"], 255)
    gaps = []
    if not text or len(text) > 40_000 or not sender or msg.defects or len(str(msg["Subject"])) > 320:
        gaps.append("请复核发件地址和原始正文")
    body = clean(text).replace("\r\n", "\n")
    quoted = current(body)
    places = [
        {"key": "subject", "label": "主题", "text": subject, "part": 0},
        {"key": "body", "label": "本次正文", "text": quoted, "part": 0},
    ]
    parts = []
    nested_sha = ""
    root = mime_id
    nested_restricted = False
    nested_pod = False
    for n, item in enumerate(msg.iter_attachments(), 1):
        if n > 12:
            gaps.append("附件数量超限，请核对原件")
            break
        name = clean(item.get_filename() or f"附件 {n}", 160)
        mime = clean(item.get_content_type(), 100)
        payload = item.get_payload(decode=True) or b""
        values = []
        try:
            if mime == "message/rfc822":
                embedded = item.get_content()
                payload = embedded.as_bytes(policy=policy.SMTP)
                nested_sha = digest(payload)
                root = clean(embedded["Message-ID"], 255)
                # Classification covers the whole original, even when the cover letter is innocuous.
                previously_restricted = nested_restricted
                nested_restricted = True
                if depth < 2:
                    inner = _parse(payload, depth + 1)
                    nested_pod |= inner["unmatched"]
                    nested_restricted = (
                        previously_restricted or inner["info"]["category"] == "restricted"
                    )
            else:
                values = _anchors(payload, mime, name)
                if not values or any(
                    len(v) > 20_000 or (not v.strip() and loc != "原图") for loc, v in values
                ):
                    raise ValueError
        except Exception:
            gaps.append(f"{name} 无法完整读取，请核对原件或索取补件")
            values = []
        for i, (label, value) in enumerate(values, 1):
            places.append(dict(key=f"p{n}.{i}", label=f"{name} · {label}", part=n, text=clean(value)))
        parts.append(
            dict(
                position=n,
                filename=name,
                raw=payload,
                mime=mime,
                sha=digest(payload),
                text="\f".join(clean(v) for _, v in values),
            )
        )
    evidence = "\n".join([body, subject] + [p["filename"] + "\n" + p["text"] for p in parts])
    # Alternatives and inline sections remain inside a downloadable .eml.
    for part in msg.walk():
        if part.get_content_maintype() == "text":
            text = part.get_content()
            nested_restricted |= custody.private(text)
            nested_pod |= bool(POD.search(text))
    if len(evidence) > 45_000:
        gaps.append("正文及附件超限，请核对全部原件")
    restricted = nested_restricted or custody.audience(parts, evidence, gaps)
    if restricted and not gaps and any(p["mime"].startswith("image/") for p in parts):
        gaps.append("图片内容需先由授权人员对照原图核实，不可自动采信。")
    if nested_sha:
        gaps.append("内嵌转发须核实原发件人和新增要求")
    if not quoted and not nested_sha:
        gaps.append("没有可核实的新正文")
    return dict(
        info=dict(
            sender=sender,
            subject=subject,
            mime_id=mime_id,
            root=root,
            body=body,
            category="restricted" if restricted else "forward" if nested_sha else "client",
        ),
        parts=parts,
        limits=gaps,
        locations=places,
        forward=nested_sha if not restricted and len(parts) == 1 and FORWARD.fullmatch(quoted) else "",
        unmatched=nested_pod or bool(POD.search(evidence)),
    )


def decode(raw):
    try:
        return _parse(raw)
    except Exception:
        # Failed parsing is a recoverable business outcome. Preserve bytes, never silent omission.
        return dict(
            info=dict(
                sender="", subject="原始来件待解析", mime_id="", root="", category="restricted", body=""
            ),
            parts=[],
            limits=["原始格式异常，需由有权人员核对原件"],
            locations=[],
            forward="",
            unmatched=False,
        )
