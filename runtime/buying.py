# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Resolve the same commercial basis for queries, previews, decisions and drafts."""

from datetime import datetime
from decimal import Decimal
from core import queue
from core.contracts import Action, COST, Edit, Plan, PROCURE, SELL, SHANGHAI, found, require
from modules.pricing import api as pricing
from modules.inquiry import api as inquiry
from modules.mailroom import api as mail
from modules.parties import api as parties
from modules.procurement import api as procurement


def _party(a, q, docs):
    party = parties.state(a, q, docs)
    sources = {d["id"]: d for d in docs}
    party["amendments_valid"] = all(
        sources.get(v["link"], {}).get("sender") == party["sender"]
        for v in q["checks"].values()
        if v.get("amendment")
    )
    return party


def _estimate(a, pk):
    require(pk, "请先指定询价。")
    q = inquiry.read(a, pk)
    docs = mail.rows(a, pk)
    party = _party(a, q, docs)
    rates = procurement.compare(a, q, party, docs)
    return q, docs, party, rates


def weight_impacts(a, current, priced, change):
    """Compare one proposed change against the exact, still applicable returned checks."""
    if not change:
        return {}
    value, sender = change
    q, docs, _, _ = priced
    prior = current["delivery"]["basis"]
    if q["basis"] != prior + 1:
        return {}
    party = _party(a, q, docs)
    if party["sender"] != sender or "amend" not in party["roles"]:
        return {}
    return procurement.weight_impacts(a, q, party, docs, current["checks"], prior, value)


def evaluate(a, pk):
    q, _, party, rates = _estimate(a, pk)
    return q, party, rates


def priced(a, pk):
    """One read of the originals, calculation and drafts for this inquiry."""
    q, docs, _, rates = _estimate(a, pk)
    drafts = pricing.rows(a, q, rates, procurement.chosen(a, pk))
    return q, docs, rates, drafts


def rows(a, pk):
    return evaluate(a, pk)[2]


def target(a, p, facts=None):
    q, party, rates = facts or evaluate(a, p.id)
    require(q["version"] == p.version)
    offer = found(next((r for r in rates if r["link"] == str(p.link)), None))
    require(offer["eligible"], "暂不能采用：" + "、".join(offer["issues"]))
    return q, party, offer


def check(a, p):
    q, _, offer = target(a, p)
    h = procurement.helpdesk.active(a).filter(inquiry=p.id).first()
    if h:
        require(h.scope.get("boundary") == mail.approval_revision(a), "批准范围变化，请退回并重新确认。")
    return procurement.check(a, p, q, offer)


def review_inputs(a, uid, facts=None):
    q, _, rates = facts or evaluate(a, uid)
    drafts = pricing.rows(a, q, rates, procurement.chosen(a, uid))
    h = next(iter(procurement.helpdesk.latest(a, uid).values()), None)
    return q, drafts, h


def submit(a, p):
    from .presentation import offer_names
    from .tracking import reply_deadline

    facts = evaluate(a, p.id)
    q, drafts, h = review_inputs(a, p.id, facts)
    name = found(offer_names(facts[2]).get(str(p.link)))
    return procurement.reviews.submit(a, p, q, drafts, h, reply_deadline(q), name)


def answer(a, p):
    item = procurement.reviews.one(a, p.id)
    return procurement.reviews.respond(a, p, item, *review_inputs(a, item.inquiry))


def select(a, p):
    facts = evaluate(a, p.id)
    q, _, offer = target(a, p, facts)
    close = None
    if procurement.reviews.protected(a, p.id):
        close = procurement.reviews.finish(a, p, *review_inputs(a, p.id, facts))
    else:
        require(p.review is None and p.review_version is None, "本票无匹配的送选。")
    if not close:
        require(procurement.office.terms(a).threshold is None, "请走指定稿送选，按预计毛利核对选用人。")
    choice = procurement.select(a, p, q, offer)
    if p.draft is None:
        require(p.draft_version is None, "请指定草稿。")
        return choice
    mark = pricing.choose(a, p, q, offer)
    if close:
        return Plan(
            close.title,
            choice.impact | mark.impact | close.impact,
            lambda: choice.apply() + mark.apply() + close.apply(),
        )
    return Plan(choice.title, choice.impact | mark.impact, lambda: choice.apply() + mark.apply())


def draft(a, p):
    q, party, offer = target(a, p)
    require(
        not procurement.helpdesk.active(a).filter(inquiry=p.id).exists(),
        "本轮核价尚未交回，请先核对协助进度。对客回复仍由原主责跟进。",
    )
    plan = pricing.save(a, p, q, party, offer)
    desk = queue.desk(a, p.id)
    if p.opened or p.edit_revision is not None:
        from .cowork import snapshot

        basis = snapshot(a, p.id)[1]
    if p.opened:
        # An independent edit need not equal the prefill, but must still be based on what it saw.
        require(
            p.opened.revision == (desk.revision if desk else 0) and p.opened.basis == basis,
            "其他设备的编辑或本票依据已变化，请对照最新内容后重新起草。",
        )
    if p.edit_revision is not None:
        require(
            desk and desk.revision == p.edit_revision and basis == desk.basis,
            "本票或其他设备的手改已变化，请重新核对。",
        )
        w = desk.view.get("working")
        require(
            w
            and w["link"] == str(p.link)
            and w["sale"]
            and Decimal(w["sale"]) == p.sale
            and w["reason"] == p.reason
            and w["valid_before"]
            and datetime.fromisoformat(w["valid_before"]).replace(tzinfo=SHANGHAI) == p.valid_before,
            "当前内容与同步的编辑不一致。",
        )
    impact = plan.impact.copy()
    if desk:
        impact["edit_revision"] = desk.revision
    latest = procurement.reviews.records(a).filter(inquiry=p.id, scope__link=str(p.link)).last()
    if latest:
        impact["review_job"] = str(latest.job_id)
        impact["review_version"] = latest.job.version
        if latest.job.state in ("offered", "accepted"):
            impact["notice"] = "保存新版本会让当前送选失效，需重新交办。"
    return Plan(plan.title, impact, plan.apply)


def drafts(a, pk):
    return priced(a, pk)[3]


ACTIONS = (
    Action(
        "draft.submit",
        "指定稿送选",
        SELL,
        procurement.reviews.Submit,
        submit,
        "请指定一位有资格的同事，仅判断本次交办的当前稿。",
    ),
    Action(
        "draft.respond",
        "接手、拒接或退还指定稿",
        COST,
        procurement.reviews.Respond,
        answer,
        "只交接本次内部选稿，原销售对客责任不变。",
    ),
    Action("draft.save", "保存草稿", SELL, pricing.Save, draft, "只生成内部草稿，不能用于正式出具。"),
    Action("buy.check", "核价", PROCURE, procurement.Decision, check, "仅核实本票当前版本的指定回价。"),
    Action(
        "buy.select",
        "选用方案",
        PROCURE,
        procurement.Pick,
        select,
        "只做内部选用。采购确认后也不发信、不订舱。",
    ),
)


def request(a, p):
    q, _, offers = evaluate(a, p.id)
    return procurement.helpdesk.ask(a, p, q, offers, mail.approval_revision(a))


def batch(a, q, party, offers, linked):
    docs = mail.unlinked_rates(a, {d["sha"] for d in linked})
    return procurement.assess_batch(a, q, party, docs, linked=linked, rates=offers)


def missing(a, q, party, offers):
    docs = mail.unlinked_rates(a, {r["sha"] for r in offers})
    return procurement.uncovered(a, q, party, docs)


def respond(a, p):
    h = procurement.helpdesk.one(a, p.id)
    q, docs, party, offers = _estimate(a, h.inquiry)
    pending, supplements = [], []
    if p.decision in ("accept", "return"):
        require(h.scope.get("boundary") == mail.approval_revision(a), "批准范围变化，请退回并重新确认。")
    if p.decision == "return":
        # Recheck the buyer's approved originals in the same read used for the action.
        _, pending, supplements = batch(a, q, party, offers, docs)
    elif p.decision == "accept":
        pending = missing(a, q, party, offers)
    return procurement.helpdesk.respond(a, p, h, q, offers, pending, supplements)


def recall(a, p):
    h = procurement.helpdesk.one(a, p.id)
    return procurement.helpdesk.recall(a, p, h, inquiry.read(a, h.inquiry))


def remember(a, p):
    h = procurement.office.source(a, p.id)
    return procurement.office.remember(a, p, inquiry.read(a, h.inquiry), h)


ASSIST = (
    Action(
        "buy.method",
        "我的核价约定",
        SELL,
        procurement.office.Remember,
        remember,
        "仅保留自己的分工建议，不扩大权限。",
    ),
    Action("buy.recall", "收回核价", SELL, Edit, recall, "对客主责可收回在途委托，已办不冒充交齐。"),
    Action(
        "buy.request",
        "请同事核价",
        SELL,
        procurement.helpdesk.Ask,
        request,
        "只请指定同事核实已有运价，接手前仍由本人跟进。",
    ),
    Action(
        "buy.respond",
        "接手或交回核价",
        PROCURE,
        procurement.helpdesk.Respond,
        respond,
        "请仅交回自己核过的当前依据，对客主责不变。",
    ),
)
