# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""A named, revocable permission for a single purpose. Never a service-account privilege."""

from datetime import datetime, timedelta

from .access import active, colleague
from .contracts import Action, Change, FOLLOW, Input, Plan, Text, When, iso, require


class Delegate(Input):
    until: When | None
    reason: Text


def identity(person):
    return dict(
        user=person.id,
        name=person.name,
        team=person.team_id,
        role=person.role,
        member_version=person.version,
    )


def terms(person, until):
    return identity(person) | dict(
        version=person.read_mandate.get("version", 0) + 1,
        granted_by=person.id,
        purpose="propose_intake",
        scope="本人负责的普通客户询价来件，仅提取待核候选",
        until=iso(until),
    )


def valid(a, member_id):
    member = active(a.team).filter(pk=member_id, role__in=FOLLOW).first()
    if not member:
        return {}
    grant = member.read_mandate
    if not grant.get("until") or grant.get("purpose") != "propose_intake":
        return {}
    if grant.get("granted_by") != member_id or not identity(member).items() <= grant.items():
        return {}
    if not datetime.fromisoformat(grant["since"]) <= a.at < datetime.fromisoformat(grant["until"]):
        return {}
    return grant


def personal(a):
    person = colleague(a, a.id)
    return dict(active=bool(valid(a, a.id)), **person.read_mandate)


def prepare(a, p):
    person = colleague(a, a.id)
    if p.until:
        require(a.at < p.until <= a.at + timedelta(days=30), "请选择未来 30 天内的截止时间。")
    before = person.read_mandate
    after = terms(person, p.until)
    title = "限时委托本人的助理读信" if p.until else "撤销本人的读信委托"

    def apply():
        person.read_mandate = after | {"since": iso(a.at)}
        person.save(update_fields=["read_mandate"])
        return [
            Change(
                "mandate", str(a.id), after["version"], before, person.read_mandate, "本人确认", p.reason
            )
        ]

    return Plan(title, dict(before=before, after=after, effect=title), apply)


DELEGATE = Action(
    "intake.delegate",
    "我的读信委托",
    FOLLOW,
    Delegate,
    prepare,
    "须另有企业许可和逐件出站许可。仅从本人有权处理的来件提议，不自动办理。撤销不重放旧请求。",
)


class WorkGrant(Delegate):
    automatic: bool = False


def work(a):
    from .contracts import COST

    if a.role not in COST:
        return {}
    member = colleague(a, a.id, COST)
    grant = member.prepare_mandate
    if (
        not grant.get("until")
        or grant.get("purpose") != "prepare_internal"
        or grant.get("granted_by") != a.id
        or not identity(member).items() <= grant.items()
        or not datetime.fromisoformat(grant["since"]) <= a.at < datetime.fromisoformat(grant["until"])
    ):
        return {}
    return grant


def give_work(a, p):
    from .contracts import COST

    person = colleague(a, a.id, COST)
    require(not p.automatic or p.until, "开启主动准备须指定截止时间。")
    if p.until:
        require(a.at < p.until <= a.at + timedelta(days=30), "请选择未来 30 天内的截止时间。")
    old = person.prepare_mandate
    new = identity(person) | dict(
        granted_by=a.id,
        purpose="prepare_internal",
        scope="本人负责或接手的询价、获准分工和内部证据摘要，仅准备，不提交。",
        automatic=p.automatic,
        until=iso(p.until),
        version=old.get("version", 0) + 1,
    )

    def apply():
        person.prepare_mandate = new | dict(since=iso(a.at))
        person.save(update_fields=["prepare_mandate"])
        return [
            Change(
                "prepare_grant",
                str(a.id),
                new["version"],
                old,
                person.prepare_mandate,
                "本人确认",
                p.reason,
            )
        ]

    return Plan(
        "限时委托我的内部助理" if p.until else "收回内部准备委托",
        dict(before=old, after=new, effect="撤销或过期后不再采用在途建议，已发请求仍可能计费。"),
        apply,
    )


WORK = Action(
    "work.delegate",
    "我的内部准备委托",
    frozenset({"sales", "lead", "buy"}),
    WorkGrant,
    give_work,
    "仅从本人授权的当前业务信息准备建议，不含外发和正式操作。",
)
