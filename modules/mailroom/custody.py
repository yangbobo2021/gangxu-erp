# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Audience and duplicate evidence are decided locally, before a reading can be scheduled."""

from collections import Counter
import re
from unicodedata import normalize

from .message import thread

PRIVATE = re.compile(
    r"发票|账单|帐单|对[账帐]|财务|应付|应收|款项|支付凭证|付款|汇款|收款|未收款|结算|"
    r"信用[单证]|借项|贷项|开户行|银行账号|收支明细|欠款|余额|核销|"
    r"invoice|statementofaccount|accountstatement|billing|credit(?:note|memo)|"
    r"debit(?:note|memo)|payment|remittance|bank(?:details|account|statement)|"
    r"balances?due|amountdue|receivables?|payables?|outstandingbalance|"
    r"[$¥€£]\d|(?:usd|rmb|cny|eur|gbp|hkd|jpy|cad|aud)\d|\d(?:usd|rmb|cny|eur|gbp|hkd|jpy|元整)",
    re.I,
)
# Positive material evidence is required for attachments. A filename alone never qualifies.
SHIPPING = re.compile(
    r"装箱|毛重|托运[参信]|箱数|件数|净重|立方|尺寸|货好|运输要求|机场|提货|发运|唛头|"
    r"packinglist|packingdetails|grossweight|shippingmark|dimensions|cargodetails|"
    r"\d(?:kg|公斤|千克|cbm|m3|箱|ctn|cartons?)",
    re.I,
)
FORWARD_TITLE = re.compile(r"^\s*(?:fwd?|转寄|转发|转呈)\s*[:：]", re.I)
COVER = re.compile(
    r"(?:(?:fw|fwd|fyi|仅供|供|烦请|请|原信|原文|邮件|原邮件|原件|以下|如下|同上|"
    r"转交|转给|转发|转寄|转呈|转供|转|重发|再次|查收|参阅|参考|留存|查阅|查照|知悉|"
    r"见附件|见下文|参看|阅|阅知|您|贵司|同事|处理|谢谢|辛苦|一并|这封|同一封|"
    r"(?:无|没有|并无|未)(?:任何|其他|再)?(?:新|新增|增补|补充|增加|更改|变更|修改|变化|变动)"
    r"(?:的)?(?:客户|业务|运输|报价|询价)?(?:需求|要求|信息|内容|指令|事项|变更|情况)?|"
    r"nos?(?:new|additional)(?:requests?|requirements?|changes?)|nochanges?))+",
    re.I,
)


def compact(text):
    return re.sub(
        r"[\s\-_.，,。:：;；!！、/()（）\u200b-\u200d\ufeff]+", "", normalize("NFKC", text)
    ).casefold()


def private(text):
    return bool(PRIVATE.search(compact(text)))


def audience(parts, evidence, gaps):
    if gaps or private(evidence):
        return True
    return any(p["mime"] != "message/rfc822" and not SHIPPING.search(compact(p["text"])) for p in parts)


_SEPARATOR = re.compile(
    r"^[-—_]{2,}\s*(?:forwarded(?:\s+message)?|original message|转发(?:的邮件|邮件)?|原始邮件)\s*[-—_]{2,}$",
    re.I,
)
_HEADER = re.compile(
    r"^(?:from|sent|date|to|cc|subject|发件人|收件人|抄送|主题|发送时间|日期)\s*[:：]", re.I
)


def _quote(suffix):
    """Remove only a transport separator and header block. Keep any changes after the quote."""
    lines = suffix.splitlines()
    if lines and _SEPARATOR.fullmatch(lines[0].strip()):
        lines = lines[1:]
        while lines and (not lines[0].strip() or _HEADER.match(lines[0].strip())):
            lines = lines[1:]
    return "\n".join(re.sub(r"^[\s>＞]+", "", s) for s in lines)


def duplicated(doc, prior, current):
    """An inline copy needs positive provenance, equal content and no additional attachment."""
    parent, inconsistent = thread(bytes(doc.raw))
    if not parent or inconsistent or parent != prior.mime_id or parent == doc.mime_id:
        return None
    suffix = doc.body[len(current) :].strip()
    quoted = _quote(suffix)
    clean_quote = re.sub(r"\s+", "", quoted)
    original = re.sub(r"\s+", "", prior.body)
    if not original or not clean_quote or clean_quote not in original:
        return None
    attachments = Counter(doc.parts.values_list("sha", flat=True))
    prior_parts = Counter(prior.parts.values_list("sha", flat=True))
    if attachments - prior_parts:
        return None
    cover = compact(current)
    same_title = compact(FORWARD_TITLE.sub("", doc.subject)) == compact(prior.subject)
    if (
        same_title
        and clean_quote == original
        and (not cover or len(cover) <= 96 and COVER.fullmatch(cover))
    ):
        return "same"
    if FORWARD_TITLE.match(doc.subject) and not re.search(
        r"\d|更正|取消|暂停|改为|调整|改动|另请|新增.{0,8}(?:时间|费用)|instead|revise", current, re.I
    ):
        return "review"
    return None
