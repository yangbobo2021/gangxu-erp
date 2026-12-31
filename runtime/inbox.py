# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""The same projections and previews serve the queue, detail page, and programmatic clients."""

import re

from pydantic import TypeAdapter, ValidationError

from core import jobs, mandates
from core.contracts import (
    Action,
    Column,
    FINANCE,
    FOLLOW,
    Edit,
    LEAD,
    Plan,
    Topic,
    allowed,
    found,
    iso,
    require,
)
from modules.inquiry import api as inquiry
from modules.inquiry.api import adoption, demands
from modules.mailroom import api as mail
from modules.mailroom.api import mailbox
from modules.parties.api import correspondent


def materials(a, d):
    docs = []
    for item in d.materials:
        doc = mailbox.evidence(a, item)
        if not item["sealed"] and a.role in FOLLOW:
            doc["reference"] = d.reference
            doc["party"] = correspondent(a, doc["sender"])
            doc["issues"] = adoption.alerts(doc)
        docs.append(doc)
    return docs


def _suggest(a, d):
    if d.job.purpose != "inquiry":
        return {}
    owner = d.job.owner if d.inquiry_id else jobs.designated(a.team, "sales")
    return dict(
        id=owner.id,
        name=owner.name,
        reason="已有询价由本票主责跟进"
        if d.inquiry_id
        else "本班唯一在岗销售，负责空运普货询价"
        if owner.role == "sales"
        else "未找到唯一在岗销售，由当班主管分工",
    )


def _row(a, d):
    docs = materials(a, d)
    facts = demands.snapshot(d)
    if d.job.purpose == "inquiry":
        draft = adoption.assemble(docs, d.decisions)
        party = next((x["party"] for x in docs if x.get("party")), {})
    else:
        draft = {}
        party = {}
    q = inquiry.read(a, d.inquiry_id) if d.inquiry_id else None
    open_items = [x for x in docs if x["status"] in ("pending", "possible_copy")]
    actionable = [x for x in open_items if not x["sealed"] and x["status"] == "pending"]
    return facts | dict(
        materials=docs,
        party=party,
        current=q,
        draft=draft,
        recommend=_suggest(a, d),
        subject=next((x["subject"] for x in reversed(docs) if not x["sealed"]), "待补证事项"),
        issues=list(dict.fromkeys(issue for x in open_items for issue in x["issues"]))
        + [
            issue
            for issue in draft.get("issues", [])
            if issue not in {i for x in open_items for i in x["issues"]}
        ],
        pending_count=len(open_items),
        unchanged=bool(
            q
            and a.id == q["owner_id"]
            and not q["pending_id"]
            and len(open_items) == len(q["holds"]) == 1
            and q["holds"][0].get("paused_version") == q["version"]
            and adoption.chaser(open_items[0], q)
        ),
        available=[x["document"] for x in actionable],
        latest=docs[-1]["received_at"],
        next_step=(
            "请授权人员核实原件内容及可见范围"
            if d.job.purpose == "finance"
            else "查明签收单归属"
            if d.job.purpose == "unmatched"
            else "请有权人员核实归属与适用范围"
            if any(x["issues"] for x in open_items) or draft.get("issues")
            else "核对补充说明"
            if open_items and q
            else "核对询价草稿"
            if open_items
            else "等待明确接手"
            if d.job.pending_id
            else "从已关联询价继续"
        ),
    )


def rows(a, pk):
    allowed(mailbox.configured(a))
    if pk:
        return [_row(a, demands.one(a, pk))]
    return [_row(a, d) for d in demands.visible(a).order_by("job__opened_at", "pk")]


def coverage(a, pk):
    allowed(a.role in FOLLOW and mailbox.configured(a))
    require(pk is None, "清单按当前授权邮箱查看。")
    return [mailbox.coverage(a)]


def original(a, pk, position):
    allowed(mailbox.configured(a))
    record = (
        demands.visible(a).filter(materials__contains=[{"document": str(pk), "sealed": False}]).first()
    )
    found(record)
    return mailbox.original(a, pk, position)


def _review(a, p, *, owner=True):
    d = demands.one(a, p.id)
    if owner:
        allowed(d.job.owner_id == a.id or a.role == LEAD)
    require(d.job.version == p.version)
    docs = materials(a, d)
    guard = dict(
        id=str(d.pk),
        version=d.job.version,
        reference=d.reference,
        owner=d.job.owner.name,
        due_at=iso(d.job.due_at),
        grant=mailbox.box(a).version,
        inquiry_version=d.inquiry.version if d.inquiry_id else None,
        evidence=[
            dict(
                id=x["document"],
                sha=x.get("sha", ""),
                current=x["status"],
                version=x["reading"].get("version"),
                authority=x["reading"].get("authority"),
                contact=x.get("party", {}),
            )
            for x in docs
        ],
    )
    return d, docs, guard


def reconcile(a, p):
    d, docs, guard = _review(a, p)
    document = str(p.document)
    item = found(
        next((x for x in docs if x["document"] == document and x["status"] == "possible_copy"), None)
    )
    original = found(
        next(
            (x for x in docs if x["document"] == item["prior"] and x["status"] in {"pending", "linked"}),
            None,
        )
    )
    require(item["intact"] and original["intact"], "请先核实两份完整原件。")
    guard |= dict(
        sha=item["sha"],
        prior_sha=original["sha"],
        effect="将此次到达归到原件，保留两份原信和历史，不采信新内容。"
        if p.duplicate
        else "保留为独立补件，交现主责核实，不改变正式询价。",
    )

    def apply():
        changes = []
        if p.duplicate:
            changes += mailbox.reconcile(a, document, item["prior"], p.reason)
            if d.inquiry_id:
                changes += inquiry.dismiss_copy(a, d.inquiry_id, document, p.reason)
        return changes + [demands.reconcile(d, document, p.duplicate, p.reason)]

    return Plan("确认同一来件" if p.duplicate else "保留为新补件", guard, apply)


def decide(a, p):
    d, docs, guard = _review(a, p)
    require(d.job.purpose == "inquiry", "本事项需先核对归属。")
    decisions = adoption.decide(docs, d.decisions, p.choices, p.reason, a.id)
    return Plan(
        "保存人工核对",
        guard
        | {
            "choices": [x.model_dump(mode="json") for x in p.choices],
            "effect": "仅保存本需求的选择，保留未核字段，不登记或外发。",
        },
        lambda: demands.update(a, d, p.reason, decisions=decisions),
    )


def stop_reading(a, p):
    doc = mailbox.authorised_doc(a, p.id)
    items = list(demands.for_document(a, p.id))
    allowed(items and all(d.job.owner_id == a.id for d in items))
    r = doc.reading
    require(r.version == p.version and r.state in ("queued", "running"), "请核对当前提取进度。")
    return Plan(
        "接管本次读信",
        dict(
            sha=doc.sha,
            subject=doc.subject,
            version=r.version,
            owner=a.name,
            reason=p.reason,
            state=r.state,
            impact="本次提取不再生效，原有办理责任和时限不变。",
        ),
        lambda: [mail.analysis.request_stop(r)],
    )


def resolve(a, p):
    d, docs, guard = _review(a, p)
    allowed(d.job.owner_id == a.id)
    require(
        d.job.state in {"open", "waiting"}
        and d.job.purpose in {"finance", "unmatched"}
        and not d.inquiry_id
        and all(x.get("intact") and not x.get("sealed") for x in docs),
        "请核实原件和未决询价，不能用归档替代办理。",
    )
    return Plan(
        "核实本事项无需继续办理",
        guard | dict(evidence=p.evidence),
        lambda: demands.resolve(d, p.evidence, p.reason),
    )


def wait(a, p):
    d, _, guard = _review(a, p)
    require(
        d.job.state not in {"linked", "resolved"} and p.next_check > a.at,
        "请选择晚于当前上海时间的跟进时间，已办结的事项不能再设提醒。",
    )
    return Plan(
        "设置跟进提醒",
        guard
        | {
            "next_check": iso(p.next_check),
            "previous_follow": iso(d.job.next_check) if d.job.state == "waiting" else None,
        },
        lambda: demands.update(a, d, p.reason, next_check=p.next_check),
    )


def dispatch(a, p):
    d, _, guard = _review(a, p, owner=False)
    require(not d.inquiry_id, "已登记，请使用询价交接入口。")
    from copy import copy

    shadow = copy(d.job)
    jobs.dispatch(a, shadow, p.decision, p.to)
    return Plan(
        "办理收件交接",
        guard
        | {
            "next_owner": shadow.owner.name,
            "pending": shadow.pending.name if shadow.pending_id else None,
        },
        lambda: demands.update(a, d, p.reason, transfer=p),
    )


def unchanged(a, p):
    d, docs, guard = _review(a, p)
    require(d.inquiry_id and d.job.purpose == "inquiry" and not d.job.pending_id)
    doc = found(next((r for r in docs if r["document"] == str(p.document)), None))
    q = inquiry.read(a, d.inquiry_id)
    require(
        adoption.chaser(doc, q)
        and doc["party"]["customer_code"] == q["customer_code"]
        and [x["document"] for x in docs if x["status"] in ("pending", "possible_copy")]
        == [str(p.document)],
        "请核实最新原文、客户和业务要求，不能按纯催件处理。",
    )
    resume = inquiry.lift(a, d.inquiry, str(p.document), p.reason)

    def apply():
        linked = mail.bind(a, q["id"], str(p.document), p.reason)
        return [
            linked,
            *resume(),
            demands.handled(a, d, q["id"], {str(p.document): linked.object}, d.decisions, p.reason),
        ]

    return Plan(
        "仅催进度，要求未变",
        guard
        | dict(
            document=str(p.document),
            sha=doc["sha"],
            text=doc["excerpt"],
            effect="关联原件并解除本次暂停。仍有效的核价继续使用，旧预览作废，不发信。",
        ),
        apply,
    )


def confirm(a, p):
    d, docs, guard = _review(a, p)
    selected = set(map(str, p.documents))
    require(len(selected) == len(p.documents), "同一原件不能重复选择。")
    require(all(str(c.document) in selected for c in p.choices), "选择涉及了本次范围以外的原件。")
    decisions = adoption.decide(docs, d.decisions, p.choices, p.reason, a.id)
    checked = {choice.field for choice in p.choices if choice.mode != "reject"}
    accepted = adoption.verify(d, docs, decisions, selected, checked)
    if "boxes" in accepted:
        require(accepted["boxes"].isdigit(), "请核对箱数。")
        accepted["boxes"] = int(accepted["boxes"])
    sources = [x for x in docs if x["document"] in selected]
    guard |= dict(
        selected=sorted(selected),
        retained=[
            x["document"] for x in docs if x["status"] == "pending" and x["document"] not in selected
        ],
        values=accepted,
        reason=p.reason,
        effect="只处理本需求，不发信、不承接、不确认价格。",
    )
    registration = new = None
    if not d.inquiry_id:
        allowed(a.id == d.job.owner_id)
        who = sources[0]["party"]
        new = inquiry.Register.model_validate(
            accepted
            | dict(
                customer_code=who["customer_code"],
                customer=who["customer"],
                contact=who["contact"],
                reference=d.reference,
                received_at=d.job.opened_at,
                due_at=d.job.due_at,
                source=sources[0]["sha"],
                to=p.to or d.job.pending_id,
            )
        )
        registration = inquiry.register(a, new)
        guard["register"] = registration.impact
    else:
        require(p.to is None, "关联原件不转责。")
        current = inquiry.read(a, d.inquiry_id)
        require(current["customer_code"] == d.customer_code and current["reference"] == d.reference)
        guard |= dict(
            target=current["id"],
            before={k: current[k] for k in accepted},
            outstanding=sorted(
                {k for doc in sources for k in adoption.outstanding(doc, current, accepted)}
            ),
        )
        inquiry.Register.model_validate(
            {k: current[k] for k in inquiry.Register.model_fields if k != "to"} | accepted
        )

    reuse = adoption.reuse(a, p, decisions, accepted, sources)
    guard["reuse"] = reuse
    guard["remaining"] = inquiry.preview_reuse(a, new, d, accepted, reuse, docs, p.reason)
    guard["independent"] = "客户及付款凭据、中转限制和采购核价另核。"

    def apply():
        changes = registration.apply() if registration else []
        target = changes[0].object if changes else str(d.inquiry_id)
        links = {}
        linkage = {}
        for doc in sources:
            linked = mail.bind(a, target, doc["document"], p.reason)
            links[doc["document"]] = linked.object
            linkage[doc["document"]] = linked
            changes.append(linked)
        if not registration:
            actual = [doc | {"link": links[doc["document"]]} for doc in sources]
            changes += inquiry.revise_received(a, target, accepted, actual, p.reason)
        if reuse:
            changes += inquiry.reuse(a, target, reuse, docs, p.reason, linkage)
        changes.append(demands.handled(a, d, target, links, decisions, p.reason))
        return changes

    return Plan(
        "新建一份询价并关联所选原件" if registration else "只关联本票所选补件并采用已核变更",
        guard,
        apply,
    )


ROLES = FOLLOW | {FINANCE}
ACTIONS = (
    mandates.DELEGATE,
    Action(
        "intake.unchanged",
        "核实仅催进度",
        FOLLOW,
        adoption.Unchanged,
        unchanged,
        "由当前对客主责核对整份原文，只解除这一封造成的暂停。",
    ),
    Action("intake.takeover", "接管读信", FOLLOW, Edit, stop_reading, "停止当次提取，原件继续保留。"),
    Action(
        "intake.resolve",
        "核清事项",
        ROLES,
        adoption.Resolve,
        resolve,
        "仅限已核清、无后续办理的独立资料。",
    ),
    Action(
        "intake.reconcile",
        "核实转发归属",
        FOLLOW,
        adoption.Reconcile,
        reconcile,
        "须确认引用原文、附言及附件，保留历史。",
    ),
    Action(
        "intake.decide", "保存核对", FOLLOW, adoption.Decide, decide, "未确认的字段保持待核，退回有据。"
    ),
    Action(
        "intake.confirm",
        "确认登记或关联",
        FOLLOW,
        adoption.Confirm,
        confirm,
        "按当前授权核实所选原件，只办理这一项。",
    ),
    Action(
        "intake.transfer", "办理交接", FOLLOW, adoption.Transfer, dispatch, "接手前仍由原经办人负责。"
    ),
    Action(
        "intake.wait", "设置跟进提醒", ROLES, adoption.Wait, wait, "仅在工作台提醒，负责人和原期限不变。"
    ),
)


def columns(keys, labels):
    return {k: Column(label) for k, label in zip(keys.split(), labels.split(), strict=True)}


TOPIC = Topic(
    "intake",
    "主动收件",
    "一项业务需求或独立核实事项一行。转发不增加需求数。",
    "inbox",
    columns(
        "id job purpose owner_id owner pending_id pending version received_at due_at next_check state outcome "
        "customer_code reference inquiry materials decisions party current draft recommend subject issues "
        "pending_count available latest next_step unchanged",
        "标识 公司任务 类别 主责标识 主责 待接人标识 待接人 版本 原始到件 回复期限 下次检查 状态 结果 "
        "客户编号 客户参考 询价标识 来件 人工决定 联系人 在办询价 草稿 建议 主题 待核 未决数 可处理原件 最近来件 下一步 可核为催问",
    ),
    ROLES,
    rows,
    tuple(act.name for act in ACTIONS) + ("intake.import",),
)
COVERAGE = Topic(
    "coverage",
    "邮箱清点",
    "独立核当前清单和最后可信位置，手工来源不计入原邮箱分母。",
    "inbox",
    columns(
        "enabled model duty folder version total received manual arrivals gaps epoch complete current "
        "observed_at last_complete problem",
        "渠道启用 模型启用 值班 文件夹 授权版本 观察数 取得数 人工数 到达数 缺口 代次 完整 当前有效 "
        "清点时刻 最近完整时刻 异常",
    ),
    FOLLOW,
    coverage,
)


def related(a, pk):
    row = demands.visible(a).filter(inquiry_id=pk).first()
    return str(row.pk) if row else None


def registration(a, q, docs):
    """Point back to each field's registration source, never infer acceptance from a match."""
    row = demands.visible(a).filter(inquiry_id=q["id"]).first()
    if not row:
        return {}
    grouped = {}
    if q["owner_id"] == a.id and not any(h.get("intake") for h in q["holds"]):
        live = {d["document"]: d["id"] for d in docs if d["category"] == "client"}
        missing = set(q["missing"]) | {key for h in q["holds"] for key in h["fields"]}
        for key, choice in row.decisions.get("accepted", {}).items():
            link = live.get(choice["document"])
            if key in missing and link:
                grouped.setdefault(link, []).append(key)
    return {"intake_id": str(row.pk), "unverified": grouped}


def weight_change(a, uid, q, origin):
    """Only the single, scoped body measurement visible to the responsible seller."""
    if not origin or len(q["holds"]) != 1 or q["missing"] or q["owner_id"] != a.id:
        return None
    (item,) = rows(a, uid)
    draft = item["draft"]
    kg = draft["suggestions"].get("gross_kg")
    if (
        item["available"] != [origin["id"]]
        or item["pending_count"] != 1
        or item["issues"]
        or draft["issues"]
        or not kg
        or kg["source"] != "body"
        or kg["document"] != origin["id"]
        or kg["quote"] not in origin["quote"]
    ):
        return None
    doc = next(m for m in item["materials"] if m["document"] == origin["id"])
    if adoption.outstanding(doc, q, {}) != ["gross_kg"]:
        return None
    try:
        value = TypeAdapter(inquiry.Weight).validate_python(kg["value"])
    except ValidationError:
        return None
    return value, doc["sender"]


def pending_origin(item, q, document):
    """One exact, currently readable client passage. Never substitute an older signed link."""
    if item["inquiry"] != q["id"] or item["reference"] != q["reference"]:
        return None
    doc = next((m for m in item["materials"] if m["document"] == document), None)
    if (
        not doc
        or document not in item["available"]
        or not doc.get("intact")
        or doc["category"] != "client"
    ):
        return None
    body = doc["original_body"]
    excerpts = [s.strip() for s in re.split(r"[。；;！!\n]", doc["excerpt"]) if s.strip()]
    weights = [
        opt["quote"]
        for opt in item["draft"]["options"]
        if opt["document"] == document
        and opt["field"] == "gross_kg"
        and opt["source"] == "body"
        and not opt["prior"]
    ]
    matches = [s for s in excerpts if not weights or any(w in s for w in weights)]
    if len(matches) != 1 or len(matches[0]) > 500 or body.count(matches[0]) != 1:
        return None
    quote = matches[0]
    start = body.index(quote)
    return dict(
        id=document,
        subject=doc["subject"],
        body=body,
        received_at=doc["received_at"],
        quote=quote,
        fragment=dict(sha=doc["sha"], start=start, end=start + len(quote)),
    )
