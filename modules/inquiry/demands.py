# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Route active clauses, not quoted history. No routing suggestion can create an inquiry."""

from datetime import timedelta
import re

from django.db.models import Q

from core import jobs
from core.access import colleague
from core.contracts import Change, FOLLOW, FINANCE, allowed, found, iso, require
from . import instructions
from .models import Demand, Inquiry

TOKEN = re.compile(
    r"(?<![A-Za-z0-9_-])(?=[a-z0-9_-]{2,48}(?![a-z0-9_-]))[a-z][a-z0-9]*[-_]?\d+[a-z0-9_-]*(?![a-z0-9_-])",
    re.I,
)
IGNORE = re.compile(r"^(?:CTN|A|B|KG|CBM|PVG|FRA|M|EUR|USD|CNY|JPY)\d+$", re.I)


def _pool(a):
    return Demand.objects.filter(job__team_id=a.team).select_related(
        "job", "job__owner", "job__pending", "inquiry", "inquiry__owner", "inquiry__pending"
    )


def visible(a):
    allowed(a.role in FOLLOW or a.role == FINANCE)
    if a.role == FINANCE:
        return _pool(a).filter(job__purpose="finance", job__owner_id=a.id)
    return _pool(a).exclude(job__purpose="finance")


def one(a, pk):
    return found(visible(a).filter(pk=pk).first())


def snapshot(d):
    return jobs.details(d.job) | dict(
        id=str(d.pk),
        customer_code=d.customer_code,
        reference=d.reference,
        inquiry=str(d.inquiry_id or ""),
        materials=d.materials,
        decisions=d.decisions,
    )


def save(d, prior, source, reason, at=None):
    if prior:
        d.job.version += 1
    d.job.save()
    d.save()
    return Change("demand", str(d.id), d.job.version, prior, snapshot(d), source, reason, at)


OTHER_ID = re.compile(
    r"(?:唛头|设备(?:号|编号)?|箱号|型号|序列号|航班(?:号)?|发票号|账单号|运单号|车牌|货号|"
    r"mark|model|serial(?: number)?|flight|awb|sku)\s*(?:更正|修正|调整|改)?[为是至]?\s*[:：#]?\s*$",
    re.I,
)
OTHER_BATCH = re.compile(
    r"另(?:一|有一|外一)?(?:批|票)|新(?:批次|一票|一批)|借用.{0,8}(?:主题|标题)|separate (?:lot|shipment)",
    re.I,
)


UNRESOLVED = re.compile(
    r"(?:其中一|某一?|哪)[批票单]|(?:两|几|多|那)[批票单].{0,12}一[批票单]|"
    r"(?:单号|编号|参考号?|哪[批票单]).{0,10}(?:不清|不确定|待核|待确认|再找|在找|稍后|再查|回头)|"
    r"(?:再|暂|等我|回头).{0,9}(?:单号|参考号|编号)|one of (?:the|those) (?:orders|shipments)",
    re.I,
)


def _keys(text):
    keys = []
    for match in TOKEN.finditer(text):
        if IGNORE.fullmatch(match[0]) or OTHER_ID.search(
            text[max(0, match.start() - 24) : match.start()]
        ):
            continue
        keys.append(match[0].upper())
    return list(dict.fromkeys(keys))


def _address(a, source, party):
    subject, body = source["subject"], source["text"]
    code = party.get("customer_code", "")
    known = set(
        _pool(a).filter(customer_code=code, job__purpose="inquiry").values_list("reference", flat=True)
    )
    known.update(
        Inquiry.objects.filter(team_id=a.team, customer_code=code).values_list("reference", flat=True)
    )
    refs = _keys(body)
    header = _keys(subject)
    # Explicit clauses in the new message take precedence over an inherited subject.
    # New references do not yet exist in the database. Never let the mere existence of
    # yesterday's subject override an unquoted request for another shipment.
    names = refs or ([] if OTHER_BATCH.search(body) or UNRESOLVED.search(body) else header)
    if source["restricted"]:
        # Billing and POD identifiers must never become a new sales reference.
        names = [k for k in names if k in known] or [k for k in header if k in known]
    if not names:
        return [("", body)]
    if len(names) == 1:
        return [(names[0], body)]
    scoped = []
    for name in names:
        lines = [
            s.strip()
            for s in re.split(r"[。\n；;]|[，,](?=\s*(?:只|仅)(?:改|调整|变更|更新|处理))", body)
            if name in _keys(s)
        ]
        related = [s for s in lines if not instructions.unchanged(s)]
        if lines and not related:
            continue
        scoped.append((name, "。".join(related)))
    return scoped or [("", body)]


def receive(a, source, party, duty, pause):
    """Save independent effects, including a sealed source with only a neutral pointer for staff."""
    customer = party.get("customer_code", "")
    if parent := source.get("possible"):
        records = list(for_document(a, parent).filter(job__purpose="inquiry")[:2])
        if len(records) == 1 and any(
            x["document"] == parent and not x["sealed"] and x["status"] in ("pending", "linked")
            for x in records[0].materials
        ):
            d = records[0]
            before = snapshot(d)
            d.materials = [
                *d.materials,
                dict(
                    document=source["document"],
                    received_at=iso(source["received"]),
                    status="possible_copy",
                    prior=parent,
                    excerpt=source["text"],
                    issues=source["limits"],
                    sealed=False,
                    amendment=True,
                    multiple=False,
                ),
            ]
            d.job.state = "open"
            changes = [save(d, before, source["document"], "引用待核，不重复派单", source["received"])]
            if d.inquiry_id:
                changes += pause(a, d.inquiry, source["document"], source["text"], source["received"])
            return changes
    refs = _address(a, source, party)
    multiple = len(refs) > 1 or len(_keys(source["text"])) > 1
    cases = [("inquiry", ref, text) for ref, text in refs]
    if source["restricted"]:
        cases = [
            (kind, ref, "")
            for kind, ref, _ in cases
            if ref
            and customer
            and _pool(a).filter(reference=ref, customer_code=customer, job__purpose="inquiry").exists()
        ]
        cases.append(("finance", "", ""))
    if source["unmatched"]:
        cases.append(("unmatched", "", ""))
    changes = []
    for purpose, ref, excerpt in cases:
        business = purpose == "inquiry"
        contact = business and ref and customer and "inquire" in party.get("roles", [])
        existing = (
            _pool(a).filter(customer_code=customer, reference=ref, job__purpose="inquiry").first()
            if contact
            else None
        )
        q = (
            Inquiry.objects.select_related("owner", "pending")
            .filter(team_id=a.team, customer_code=customer, reference=ref)
            .first()
            if contact
            else None
        )
        issues = []
        verified = bool(contact and (not (q or existing) or "amend" in party.get("roles", [])))
        if not verified and business:
            issues.append("需核实本票客户参考、发件联系人及询价或更改权限")
        if business and multiple and (not excerpt or len(_keys(excerpt)) > 1):
            issues.append("多票范围待澄清，不能将共用内容归给任一票")
        sealed = source["restricted"] and purpose != "finance"
        if sealed:
            issues = ["混合原件已隔离，请有权人员拆分后补证"]
        else:
            issues += source["limits"]
        instant = source["received"]
        earlier = source.get("earlier_parts", {})
        history = (
            {
                m["document"]
                for m in existing.materials
                if not m["sealed"] and m["status"] in ("linked", "pending")
            }
            if existing and verified
            else set()
        )
        reused = [n for n, ids in earlier.items() if history.intersection(ids)]
        record = bool(
            reused
            and len(reused) == len(earlier)
            and not multiple
            and not issues
            and instructions.for_records(source["subject"], excerpt)
        )
        if existing and verified:
            d = existing
            prior = snapshot(d)
            if not record:
                # A previous wait is history. Its time must not reappear on a later correction.
                checkpoint = min(instant + timedelta(minutes=30), d.job.due_at)
                if d.job.state == "open":
                    checkpoint = min(checkpoint, d.job.next_check)
                d.job.state = "open"
                d.job.outcome = ""
                d.job.next_check = checkpoint
            if instant < d.job.opened_at and not d.inquiry_id:
                d.job.opened_at = instant
                d.job.due_at = min(d.job.due_at, instant + timedelta(hours=2))
        else:
            owner = (
                q.owner
                if q and verified
                else jobs.designated(a.team, FINANCE)
                if purpose == "finance"
                else duty
            )
            # When no qualified finance colleague exists a lead holds only a neutral escalation.
            if purpose == "finance" and owner.role != FINANCE:
                purpose, sealed = "escalation", True
                issues = ["请主管安排具备财务权限的接手人"]
            job = jobs.open_job(a, purpose, owner, instant, q.due_at if q and verified else None)
            if q and verified:
                job.pending = q.pending
            d = Demand(
                job=job,
                customer_code=customer if business else "",
                reference=ref,
                inquiry=q if verified else None,
            )
            prior = {}
        item = dict(
            document=source["document"],
            received_at=iso(instant),
            status="filed" if record else "pending",
            historical_parts=reused,
            excerpt=excerpt if not sealed else "",
            issues=issues,
            sealed=sealed,
            amendment=bool(prior or q),
            multiple=multiple,
        )
        d.materials = [*d.materials, item]
        reason = "旧附件仅留档，无业务更改" if record else "待核来件，未采信"
        changes.append(save(d, prior, source["document"], reason, instant))
        if q and verified and not record:
            changes += pause(a, q, source["document"], excerpt, instant)
    return changes


def check_manual(a, p):
    require(
        not _pool(a).filter(reference=p.reference, customer_code=p.customer_code).exists(),
        "这份客户参考已有来件，请从收件事项核实，不能绕开未决依据。",
    )


def for_document(a, document):
    return _pool(a).filter(materials__contains=[{"document": str(document)}]).order_by("id")


def replace_plan(a, member, substitute):
    rows = list(_pool(a).filter(Q(job__owner_id=member) | Q(job__pending_id=member)).order_by("pk"))
    new = colleague(a, substitute, FOLLOW | {FINANCE}) if rows else None
    versions = {str(d.pk): d.job.version for d in rows}

    def apply(reason):
        changes = []
        for d in rows:
            before = snapshot(d)
            if d.job.owner_id == member:
                d.job.owner = new
            if d.job.pending_id in (member, d.job.owner_id):
                d.job.pending = None
            changes.append(save(d, before, "主管停权同步交接", reason))
        return changes

    return versions, apply


def sync_inquiry(a, q, reason):
    result = []
    for d in _pool(a).filter(inquiry=q["id"]):
        if (d.job.owner_id, d.job.pending_id) == (q["owner_id"], q["pending_id"]):
            continue
        before = snapshot(d)
        d.job.owner = colleague(a, q["owner_id"])
        d.job.pending = colleague(a, q["pending_id"]) if q["pending_id"] else None
        result.append(save(d, before, q["id"], reason))
    return result


def handled(a, d, inquiry_id, linked, decisions, reason):
    before = snapshot(d)
    q = Inquiry.objects.select_related("owner", "pending").get(pk=inquiry_id, team_id=a.team)
    d.inquiry = q
    d.job.owner, d.job.pending = q.owner, q.pending
    d.materials = [
        item | {"status": "linked", "link": linked[item["document"]]}
        if item["document"] in linked
        else item
        for item in d.materials
    ]
    d.decisions = decisions
    d.job.state = (
        "open"
        if any(item["status"] in ("pending", "possible_copy") for item in d.materials)
        else "linked"
    )
    d.job.outcome = str(q.pk)
    return save(d, before, ",".join(linked), reason)


def unbind(a, link, reason):
    changes = []
    for d in _pool(a).filter(materials__contains=[{"link": str(link), "status": "linked"}]):
        before = snapshot(d)
        d.materials = [
            m | {"status": "detached"} if m.get("link") == str(link) else m for m in d.materials
        ]
        d.job.state = "open"
        # A detached source cannot be silently promoted again.
        d.decisions = d.decisions | {
            "accepted": {
                key: v
                for key, v in d.decisions.get("accepted", {}).items()
                if any(m["document"] == v["document"] and m["status"] != "detached" for m in d.materials)
            }
        }
        changes.append(save(d, before, str(link), reason))
    return changes


def update(a, d, reason, *, decisions=None, transfer=None, next_check=None):
    before = snapshot(d)
    if decisions is not None:
        d.decisions = decisions
    if transfer is not None:
        require(not d.inquiry_id, "已登记，请从询价的交接入口办理。")
        jobs.dispatch(a, d.job, transfer.decision, transfer.to)
    if next_check:
        require(next_check > a.at, "下次复查应在当前时间之后。")
        d.job.next_check = next_check
        d.job.state = "waiting"
    return [save(d, before, str(d.id), reason)]


def reconcile(d, document, duplicate, reason):
    from copy import deepcopy

    before = deepcopy(snapshot(d))
    item = next(x for x in d.materials if x["document"] == document)
    item["status"] = "copy" if duplicate else "pending"
    item["issues"] = [] if duplicate else ["转交附言作为独立补件，仍需有权联系人另行核实。"]
    d.job.state = (
        "open" if any(x["status"] in ("pending", "possible_copy") for x in d.materials) else "linked"
    )
    return save(d, before, document, reason)


def outstanding(a):
    return _pool(a).exclude(job__state__in=("linked", "resolved")).defer("decisions", "materials")


def resolve(d, evidence, reason):
    before = snapshot(d)
    d.job.state = "resolved"
    d.job.pending = None
    d.job.outcome = "核清无需办理"
    return [save(d, before, evidence, reason)]


def origins(a):
    # The first-reply clock follows the customer work even when its presentation changes.
    return {
        str(q): str(d)
        for q, d in _pool(a)
        .filter(inquiry__isnull=False)
        .order_by("-job__opened_at")
        .values_list("inquiry_id", "id")
    }
