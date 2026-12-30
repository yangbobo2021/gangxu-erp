# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Trusted assembly. A directory entry is not a grant. Resolve once per authorized request."""

from functools import cached_property
from django.conf import settings
from core.contracts import Column, COST, Topic, allowed, require
from modules.mailroom import api as mail
from modules.procurement import api as procurement
from . import buying

SOURCES = (*procurement.facts.SOURCES,)


def visible(a):
    active = [s for s in SOURCES if a.role in s.roles and s.key not in settings.GX_DISABLED_SOURCES]
    require(len(active) == len({s.key for s in active}), "发现重复能力，需由主管核对。")
    return {s.key: s for s in active}


def catalog(a):
    return {key: s.describe() for key, s in visible(a).items()}


class Evidence:
    def __init__(self, a, uid):
        self.actor = a
        self.uid = str(uid)

    @cached_property
    def basis(self):
        return buying._estimate(self.actor, self.uid)

    @property
    def q(self):
        return self.basis[0]

    @cached_property
    def limited(self):
        desk = procurement.helpdesk
        h = desk.active(self.actor).filter(inquiry=self.uid).first()
        if not h:
            h = next(iter(desk.latest(self.actor, self.uid).values()), None)
        if (
            h
            and h.job.owner_id == self.actor.id
            and h.scope.get("fixed")
            and self.q["owner_id"] != self.actor.id
        ):
            return h
        return None

    @property
    def rates(self):
        if self.limited:
            return procurement.helpdesk.bounded(self.limited, self.basis[3])
        return self.basis[3]

    @cached_property
    def inventory(self):
        return None if self.limited else mail.inventory(self.actor, self.uid)

    @cached_property
    def revision(self):
        return mail.approval_revision(self.actor)

    @cached_property
    def supplements(self):
        q, docs, party, rates = self.basis
        rows = buying.batch(self.actor, q, party, rates, docs)[2]
        if self.limited:
            return [s for s in rows if s["parent_link"] in self.limited.scope["links"]]
        return rows


def rows(a, pk, only=None):
    require(pk, "请指定业务对象。")
    sources = visible(a)
    if only is not None:
        allowed(only in sources)
        sources = {only: sources[only]}
    context = Evidence(a, pk)
    return [entry.inspect(context) for entry in sources.values()]


TOPIC = Topic(
    "evidence",
    "业务判断",
    "仅查询获权的证据来源。查完可见数据不等于业务范围完整。",
    "compare",
    {
        k: Column(v)
        for k, v in zip(
            "source version title state summary value origins".split(),
            "来源 含义版本 名称 可证状态 判断 已核数据 来源版本".split(),
            strict=True,
        )
    },
    COST,
    rows,
)
