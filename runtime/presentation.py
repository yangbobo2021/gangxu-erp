# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""A small typed vocabulary for the standard and temporary surfaces."""

import json
import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AliasChoices, Field, StringConstraints, field_validator, model_validator
from pydantic.json_schema import SkipJsonSchema

from core.agent import Skill
from core.contracts import SELL, LEAD, Input, Problem, Text, Version, allowed, found, require

Tab = Literal["summary", "compare", "sources", "drafts", "history"]
Task = Literal[
    "owner",
    "open",
    "follow",
    "compare",
    "arrange",
    "how",
    "changes",
    "prefill",
    "readback",
    "source",
    "no_execution",
    "keep_draft",
    "unsupported",
]
Panel = Literal["offers", "costs", "terms"]
Sale = Annotated[str, StringConstraints(pattern=r"^\d{1,10}(\.\d{1,2})?$")]
IntegerPrice = Annotated[int, Field(strict=True, gt=0, le=9999999999)]
RowFilter = Literal["all", "eligible", "blocked"]
PartKey = Annotated[str, StringConstraints(pattern=r"^Q(?:[1-9]|1[0-2])$")]


class Goal(Input):
    # Only offer references. Literal answers from older clients still need exact coverage.
    part: PartKey | SkipJsonSchema[Text] = Field(
        description="本轮 parts 中的编号，如 Q1。不要重抄原话。"
    )
    tasks: list[Task] = Field(
        min_length=1,
        max_length=12,
        description="仅含 part 和 tasks。表格、筛选、排序、焦点和面板用 arrange，禁止代办用 no_execution，保留编辑用 keep_draft。可多选。",
    )

    @model_validator(mode="before")
    @classmethod
    def legacy_boundary(cls, raw):
        """Only read old spellings at the boundary. Never infer a task from an empty list."""
        if not isinstance(raw, dict) or not isinstance(raw.get("tasks", []), list):
            return raw
        item = dict(raw)
        limit = item.pop("limit", None)
        if limit not in (None, "no_execution", "keep_draft"):
            raise ValueError("办理限制无效。")
        entries = ["no_execution" if t == "hold" else t for t in item.get("tasks", [])]
        if limit:
            entries.append(limit)
        return item | {"tasks": entries}


class TableOptions(Input):
    panels: list[Panel] = Field(default=["offers", "costs", "terms"], max_length=3)
    columns: list[str] = Field(default=["code", "cost", "days", "status"], max_length=6)
    sort: Literal["days", "cost"] = "cost"


class Layout(TableOptions):
    scope: RowFilter = "all"
    only: Text | None = None
    # Omitted for old single-row and full-table snapshots.
    members: list[Text] = Field(default=[], max_length=10, exclude_if=lambda values: not values)


class RowRestriction(Input):
    only: Literal["eligible", "blocked"] = Field(description="仅留可核价或仅留不可核价的行。")
    instruction: Text = Field(
        description="仅摘录明确限制显示范围的原话，取 parts 中的文字，不填编号。询问资格用 all。"
    )
    answer: Literal["visible", "all"] = Field(
        default="visible", description="通常只答所留行。另要求解释全部时才用 all。"
    )


class InquiryReview(TableOptions):
    # 'scope' in an offer is freight coverage. Old plans and saved layouts keep their wire key.
    row_filter: Literal["all"] | RowRestriction | SkipJsonSchema[Literal["eligible", "blocked"]] = Field(
        default="all",
        validation_alias=AliasChoices("row_filter", "scope"),
        description="资格核对用 all，含不可用原因。仅当用户明确要求排除其他行时，提供筛选对象和原话。",
    )
    goals: list[Goal] = Field(
        min_length=1,
        max_length=12,
        description="按原序分配全部编号，每个恰好一次。每项只有 part 和 tasks。筛选等参数放在工具顶层。",
    )
    tab: Tab = "summary"
    codes: list[str] = Field(
        default=[], max_length=10, description="仅标记行，不筛选。没有标记要求时留空。"
    )

    @field_validator("row_filter", mode="before")
    @classmethod
    def unpack_restriction(cls, value):
        # A transport may encode this union as a single JSON value. Never decode twice.
        if not isinstance(value, str) or not value.lstrip().startswith(("{", '"')):
            return value
        if len(value) > 2048:
            raise ValueError("筛选对象过长。")

        def unique_fields(pairs):
            obj = dict(pairs)
            if len(obj) != len(pairs):
                raise ValueError("筛选字段重复。")
            return obj

        try:
            decoded = json.loads(value, object_pairs_hook=unique_fields)
        except RecursionError:
            raise ValueError("筛选对象嵌套过深。") from None
        if not isinstance(decoded, dict) and decoded != "all":
            raise ValueError("仅接受完整筛选对象或全部。")
        return decoded

    @field_validator("row_filter")
    @classmethod
    def require_restriction(cls, value, info):
        # Only the application can read older serialized answers. Fresh tool calls need evidence.
        if isinstance(value, str) and value != "all" and not (info.context or {}).get("read_answer"):
            raise ValueError("筛选缺少原话。")
        return value

    @model_validator(mode="before")
    @classmethod
    def isolate_edits(cls, data):
        """Editing inputs are never read from a read-only proposal or an unrelated goal."""
        if not isinstance(data, dict):
            return data
        if "sale" in cls.model_fields and isinstance(data.get("goals"), list):
            wants_edit = keep_draft = False
            for goal in data["goals"]:
                values = goal.model_dump() if isinstance(goal, Goal) else goal
                if not isinstance(values, dict):
                    continue
                tasks = values.get("tasks")
                keep_draft |= values.get("limit") == "keep_draft"
                if isinstance(tasks, list):
                    keep_draft |= "keep_draft" in tasks
                    wants_edit |= "prefill" in tasks
            if wants_edit and not keep_draft:
                return data
        # Some providers send optional parameters even when unused. All other keys remain strict.
        return {k: v for k, v in data.items() if k not in {"sale", "prefill_code"}}


class Proposal(InquiryReview):
    prefill_code: str | None = Field(default=None, description="仅预填时，给出唯一目标方案编号")
    sale: Sale | IntegerPrice | None = Field(
        default=None,
        description="只给原话中售价的纯数字字符串，最多两位小数，不含币种或单位。未指定时省略。",
    )

    @field_validator("sale", mode="before")
    @classmethod
    def decimal_literal(cls, value):
        # JSON may decode a decimal amount as a number. Never round to fit the
        # contract. Exact agreement with the question is checked separately.
        return str(value) if type(value) is float else value


class FullReview(InquiryReview):
    # The SDK rebuilds tools from field annotations. Keep unexpected restrictions
    # readable for independent verification, but never advertise them as a choice.
    row_filter: Literal["all"] | SkipJsonSchema[RowRestriction | Literal["eligible", "blocked"]] = Field(
        default="all",
        validation_alias=AliasChoices("row_filter", "scope"),
        description='本轮只可用字符串 "all"，建议省略该参数。',
    )

    @classmethod
    def model_json_schema(cls, **kwargs):
        # Clients read the same type catalogue for saved answers on every turn.
        # Only the current properties are callable, and only those reach the SDK.
        schema = super().model_json_schema(**kwargs)
        catalogue = InquiryReview.model_json_schema(**kwargs)
        schema.setdefault("$defs", {}).update(catalogue["$defs"])
        return schema


class FullProposal(FullReview, Proposal):
    pass


class FollowReview(FullReview):
    displayed_part: PartKey | None = Field(
        default=None,
        description="只读追问当前并列的一组方案时，填指代 displayed 的问题编号。改问全体或另行点名请省略。",
    )


class FollowProposal(FollowReview, Proposal):
    pass


def displayed(tab, view):
    if tab == "compare" and view and view["tab"] == "compare":
        return (view.get("layout") or {}).get("members", [])
    return []


def skill(*, editable=False, can_filter=True, can_follow=False):
    md = Path(__file__).parent / "skills/desk/SKILL.md"
    public, boundary, editing = md.read_text().partition("\n## 草稿参数\n")
    if not boundary:
        raise ValueError("缺少草稿参数边界。")
    schema = Proposal if editable else InquiryReview
    before, marker, rest = public.partition("\n## 限定行范围\n")
    if not marker:
        raise ValueError("缺少行筛选边界。")
    if can_follow and not can_filter:
        schema = FollowProposal if editable else FollowReview
        public = (
            before
            + "\ndisplayed 是当前已展示的一组方案。只读追问这组时，填 displayed_part 指明对应的 Q 编号。不要用 codes、预填对象或单行焦点推断范围。改问其他方案、全部或要求编辑时省略。"
        )
    elif not can_filter:
        schema = FullProposal if editable else FullReview
        public = (
            before + '\n本轮不缩小行范围。省略 row_filter 或填字符串 "all"，按当前权限核对全部回价。'
        )
    else:
        public = before + "\n" + rest
    text = public + (
        "\n" + editing if editable else "\n当前只可查询。需要预填时只标明该诉求，不提供编辑参数。"
    )
    return Skill.from_markdown("organize_inquiry", "逐问查询并安排工作区", text, schema)


class Working(Input):
    link: UUID
    sale: Sale | Literal[""] = ""
    valid_before: str = Field(default="", max_length=16)
    reason: str = Field(default="", max_length=240)


class DraftFocus(Input):
    id: UUID
    sequence: Version
    version: Version


class Fragment(Input):
    sha: str = Field(pattern=r"^[a-f0-9]{64}$")
    start: int = Field(strict=True, ge=0)
    end: Version


class View(Input):
    tab: Tab
    layout: Layout | None = None
    link: UUID | None = None
    marked: list[UUID] = Field(default=[], max_length=10)
    origin: UUID | None = None
    fragment: Fragment | None = Field(default=None, exclude_if=lambda v: v is None)
    draft: DraftFocus | None = Field(default=None, exclude_if=lambda v: v is None)
    working: Working | None = None


def validate(a, facts, view):
    allowed(view["tab"] in facts["tabs"])
    layout = view["layout"]
    if layout:
        allowed("compare" in facts["tabs"])
        require("offers" in layout["panels"] and "code" in layout["columns"], "比选需要方案标识。")
        for key in ("panels", "columns"):
            require(len(set(layout[key])) == len(layout[key]), "重复列或组件。")
        allowed(set(layout["columns"]) <= set(facts["fields"]) | {"status"})
        if code := layout.get("only"):
            picked = [r for r in facts["rates"] if r["code"] == code]
            require(len(picked) == 1 and view["link"] == picked[0]["link"])
            require(set(view["marked"]) <= {view["link"]})
        if members := layout.get("members"):
            require(not layout.get("only") and 2 <= len(set(members)) == len(members))
            eligible = layout["scope"]
            selected = [
                r
                for r in facts["rates"]
                if r["code"] in members
                and (eligible == "all" or r["eligible"] == (eligible == "eligible"))
            ]
            keys = {r["link"] for r in selected}
            require(len(selected) == len(members) and {r["code"] for r in selected} == set(members))
            require(
                view["link"] in keys and set(view["marked"]) <= keys, "实际选中的回价不在点名范围内。"
            )
    rows = {r["link"]: r for r in facts["rates"]}
    if view["link"]:
        found(rows.get(view["link"]))
    require(set(view["marked"]) <= set(rows))
    if focus := view.get("draft"):
        allowed("drafts" in facts["tabs"])
        require(
            view["tab"] == "drafts"
            and any(all(d[k] == v for k, v in focus.items()) for d in facts["drafts"]),
            "当前草稿与拟查看的版本不一致。",
        )
    if piece := view.get("fragment"):
        doc = facts.get("pending")
        require(
            doc and view["origin"] == doc["id"] and piece == doc["fragment"], "补件指向或片段已变化。"
        )
    elif view["origin"]:
        require(view["origin"] in {m["id"] for m in facts["docs"]})
    w = view["working"]
    if w:
        allowed(can_edit(a, facts["q"]))
        require(found(rows.get(w["link"]))["checked"], "采购需先核价。")
        if w["valid_before"]:
            datetime.strptime(w["valid_before"], "%Y-%m-%dT%H:%M")
    return view


def can_edit(a, q):
    return a.role in SELL and (a.role == LEAD or a.id == q["owner_id"])


def question_parts(question):
    """Lossless labels for this turn only. No business interpretation or numeric rewriting."""
    parts = {}
    start = 0
    for stop in re.finditer(r"(?:[，、。！？?!；;\n]|,(?![0-9]))+\s*", question):
        if len(parts) == 11:
            break
        if question[start : stop.start()].strip():
            parts[f"Q{len(parts) + 1}"] = question[start : stop.end()]
            start = stop.end()
    if start < len(question):
        parts[f"Q{len(parts) + 1}"] = question[start:]
    return parts


def bind_goals(question, plan):
    keys = [g.part for g in plan.goals]
    if not any(re.fullmatch(r"Q[0-9]+", key) for key in keys):
        return plan, coverage(question, plan.goals)
    parts = question_parts(question)
    require(keys == [key for key in parts if key in keys], "本轮问题编号有重复、错位或无效引用。")
    goals = [g.model_copy(update={"part": parts[g.part]}) for g in plan.goals]
    missing = [text for key, text in parts.items() if key not in keys]
    return plan.model_copy(update={"goals": goals}), missing


def coverage(question, goals):
    # Preserve unmatched spans, even if a provider returns a superficially valid subset.
    def compact(s):
        return re.sub(r"[\s，、。！？?,!；;：:]", "", s)

    left = compact(question)
    gaps = []
    for item in goals:
        part = compact(item.part)
        require(part and part in left, "回答片段未对应原话。")
        gap, _, left = left.partition(part)
        if gap:
            gaps.append(gap)
    return gaps + ([left] if left else [])


def code_token(code):
    return re.compile(r"(?<![a-z0-9_-])" + re.escape(code) + r"(?![a-z0-9_-])", re.I)


VENDOR_LABELS = {"A": "甲", "B": "乙", "C": "丙"}


def aliases(rows):
    """Training vendors A/B/C keep their designation irrespective of the visible row order."""
    labels = {}
    for letter, label in VENDOR_LABELS.items():
        matches = [r for r in rows if r["code"].startswith(letter + "-")]
        if len(matches) == 1 and "待核供应商及报价号" not in matches[0]["issues"]:
            labels[label] = matches[0]["code"]
    return labels


def offer_names(rows):
    """Use the whole authorized set, never a sort position or a filtered subset."""
    shorthand = {code: label for label, code in aliases(rows).items()}
    return {
        r["link"]: dict(
            label=shorthand.get(r["code"], r["code"]),
            supplier=r["supplier"],
            link_version=r["link_version"],
        )
        for r in rows
    }


def named_rates(text, rows):
    labels = aliases(rows)
    names = {code for alias, code in labels.items() if alias in text}
    return [r for r in rows if r["code"] in names or code_token(r["code"]).search(text)]


def explicit_single(plan, rows):
    # A marked row or an editing target by itself never authorizes hiding the others.
    for goal in plan.goals:
        if not {"compare", "arrange"} & set(goal.tasks):
            continue
        name = re.match(
            r"^\s*(?:请)?(?:只|仅)(?:给我)?(?:看|显示|列出|保留|展示)\s*([甲乙丙]|[a-zA-Z]+-\d+)(?![0-9a-zA-Z-])",
            goal.part,
        )
        if name and not goal.part.rstrip().endswith("、") and not _ALL_ROWS.search(goal.part):
            matched = named_rates(goal.part, rows)
            if len(matched) == 1 and matched == named_rates(name[1], rows):
                return matched[0]
    return None


_ALL_ROWS = re.compile(r"(?:全部|所有|每(?:一|份|行|个|家)|全体|整张表|全表)")
_MARK = re.compile(r"(?:高亮|标出|标记|突出|焦点|聚焦|点亮)")
_TOGETHER = re.compile(
    r"(?:对[照比]|比较|并[排列]|一起|同[屏表]|列出|[摆放]到|按(?:成本|时效)|排序|[只仅](?:看|留|展示|显示|保留))"
)


def named_display(plan, rows):
    """Keep explicit row sets, emphasis and editing independent. No provider-supplied IDs."""
    members, marks = [], []
    # A list linked by the Chinese item separator may occupy multiple tool parts.
    text, tasks = "", set()
    for goal in plan.goals:
        text += goal.part
        tasks.update(goal.tasks)
        if text.rstrip().endswith("、"):
            continue
        clause, kinds = text, tasks
        text, tasks = "", set()
        if not kinds.intersection({"arrange", "compare"}) or re.search(
            r"不要|不必|不用|别|禁止|无需", clause
        ):
            continue
        mark = _MARK.search(clause)
        naming = clause[: mark.start()] if mark else clause
        if mark:
            marks.extend(r for r in named_rates(clause[mark.end() :], rows) if r not in marks)
        candidates = named_rates(naming, rows)
        if len(candidates) < 2 or _ALL_ROWS.search(naming) or not _TOGETHER.search(naming):
            continue
        require(not members or candidates == members, "本次包含不同的并列范围，请分别核对。")
        members = candidates
    return members, marks


def draft_target(plan, question, rows, marked):
    """Resolve an editable offer independently of table order, sorting and highlights."""
    part = " ".join(g.part for g in plan.goals if "prefill" in g.tasks)
    named = named_rates(part, rows)
    if not named:
        named = named_rates(question, rows)
    if len(named) > 1:
        return None
    if plan.prefill_code:
        requested = [r for r in rows if r["code"] == plan.prefill_code]
        if len(requested) != 1 or (named and named != requested):
            return None
        # A list of options alone cannot authorize choosing one of them.
        if not named and len(marked) > 1:
            return None
        return requested[0]
    if named:
        return named[0] if not marked or named[0] in marked else None
    # An earlier single-code proposal can still identify one option by its name.
    return marked[0] if len(marked) == 1 else None


def comparison_sources(facts, rates):
    """Resolve only the same authorized versions as the comparison, never provider links."""
    documents = {d["id"]: d for d in facts["docs"]}
    sources = {}

    def include(label, link, sha, version=None):
        doc = documents.get(link)
        if doc and doc["sha"] == sha and (version is None or doc["version"] == version):
            sources[link] = {"label": label, "origin": link, "filename": doc["filename"]}

    preference = facts["q"]["checks"].get("preference")
    if preference:
        include("客户中转要求", preference.get("link"), preference.get("source"))
    for rate in rates:
        code = rate["code"]
        include(f"{code} 供应商回价", rate["link"], rate["sha"], rate["link_version"])
        for proof in rate["transfer_sources"]:
            include(f"{code} 供应商补证", proof["link"], proof["sha"], proof["link_version"])
    return list(sources.values())


# A display qualifier must describe rows, not just a restriction on taking action.
# Keep this small grammar separate from deciding the actual eligibility of an offer.
_DISPLAY_SUBSET = re.compile(
    r"请?\s*(?:在?(?:比选)?表格?[中里内]?)?\s*(?:只|仅)\s*"
    r"(?:保留|留|列出?|看|显示|展示|含)\s*"
    r"(?P<condition>[^，、。！？?,!；;\n]+?)"
    r"(?P<target>的(?:[一二两三四五六七八九十\d]+(?:家|份|条|行|个))?|的?(?:行|方案|回价|报价|供应商))"
)


def filter_evidence(parts):
    """Conservative display operators only. Never infer a task or eligibility from text."""
    permitted = set()
    for part in parts.values():
        clause = part.strip(" \r\n\t，、。！？?,!；;")
        display = _DISPLAY_SUBSET.fullmatch(clause)
        if not display:
            continue
        condition = display["condition"].strip()
        if not condition or re.search(r"全部|所有|每一?|全体", condition):
            continue
        permitted.add(clause)
    return permitted


def comparison_scope(question, plan):
    restriction = plan.row_filter
    if not isinstance(restriction, RowRestriction):
        return restriction, False
    quote = restriction.instruction
    require(quote in question, "筛选未对应本次原话。")
    # A copied question or an instruction to show all rows is not authority to hide rows.
    clause = quote.strip(" \r\n\t，、。！？?,!；;")
    read_only = not any("prefill" in goal.tasks for goal in plan.goals)
    for authorized in filter_evidence(question_parts(question)):
        if not clause or not authorized.endswith(clause):
            continue
        if not re.search(r"(?:只|仅)", clause):
            continue
        for goal in plan.goals:
            if authorized in goal.part and (
                "arrange" in goal.tasks or (read_only and "compare" in goal.tasks)
            ):
                return restriction.only, False
    require(any("compare" in g.tasks for g in plan.goals), "请单独说明筛选范围。")
    return "all", True


def draft_focus(facts, scope, plan):
    """Bind a request to one real draft, regardless of ordering or layout."""
    drafts = [d for d in facts["drafts"] if not scope or d["link"] in {r["link"] for r in scope}]
    if not drafts:
        return None
    if len(scope) == 1:
        statement = " ".join(g.part for g in plan.goals if "open" in g.tasks or "arrange" in g.tasks)
        editions = set(re.findall(r"第\s*(\d+)\s*版", statement))
        if editions:
            drafts = [d for d in drafts if str(d["sequence"]) in editions]
            require(len(drafts) == 1, "未能唯一确定所要查看的草稿版本。")
        elif re.search(r"(?:打开|查看|切到|看)[^，。！？]{0,18}(?:上一版|旧稿|旧版)", statement):
            drafts = sorted(drafts, key=lambda d: d["sequence"], reverse=True)[1:2]
            require(drafts, "没有可核实的上一版。")
        else:
            drafts.sort(key=lambda d: d["sequence"], reverse=True)
    return {k: drafts[0][k] for k in ("id", "sequence", "version")}


def decide(a, facts, request, plan, prior):
    plan, gaps = bind_goals(request["question"], plan)
    tasks = {task for item in plan.goals for task in item.tasks}
    # A mixed proposal cannot tell us which part is missing. Keep the verified facts
    # and the ambiguity, and prevent a partial request from opening a new edit.
    for goal in plan.goals:
        if "unsupported" in goal.tasks and len(set(goal.tasks)) > 1:
            gaps.append(f"「{goal.part}」已列出能核对的结果，其余要求无法区分，请拆开说明。")
    q = facts["q"]
    reference = q["reference"]
    if reference and "-" in reference:
        prefix = reference.rsplit("-", 1)[0]
        other = re.findall(
            r"(?<![a-zA-Z0-9_-])" + re.escape(prefix) + r"-[a-zA-Z0-9]+(?![a-zA-Z0-9_-])",
            request["question"],
            re.I,
        )
        require(
            all(ref.upper() == reference.upper() for ref in other),
            "点名对象与本票不符，请核定目标后再继续。",
        )
    held = prior.get("working") if prior else None
    rows = facts["rates"]
    if "compare" in facts["tabs"] and tasks & {
        "compare",
        "arrange",
        "prefill",
        "changes",
        "open",
        "owner",
    }:
        question = request["question"]
        mentioned = set(question) & set(VENDOR_LABELS.values())
        codes = re.findall(r"(?<![\w-])([A-Za-z]+-\d+)(?![A-Za-z0-9_-])", question, re.ASCII)
        # A customer or inquiry identifier may share the supplier-code format. It cannot
        # identify an editing target by itself, even if the proposal included one.
        identifiers = {reference.upper()}
        if "prefill" not in tasks or named_rates(question, rows):
            identifiers.add((q.get("customer_code") or "").upper())
        unresolved = any(
            code.upper() not in identifiers
            and sum(r["code"].upper() == code.upper() for r in rows) != 1
            for code in codes
        )
        if unresolved or mentioned - aliases(rows).keys():
            raise Problem(code="rate_reference")
    restriction = plan.row_filter
    scope, ignored_filter = comparison_scope(request["question"], plan)
    matching = [r for r in rows if scope == "all" or r["eligible"] == (scope == "eligible")]
    answer_all = isinstance(restriction, RowRestriction) and restriction.answer == "all"
    single = explicit_single(plan, rows)
    group, highlights = named_display(plan, rows)
    displayed_subject = None
    if part := getattr(plan, "displayed_part", None):
        # Only a verified group on the current revision is referable. Never edit by reference.
        members = displayed(request["tab"], prior)
        displayed_subject = question_parts(request["question"]).get(part)
        require(
            members
            and scope == "all"
            and not ignored_filter
            and not (single or group or "prefill" in tasks)
            and not _ALL_ROWS.search(request["question"])
            and not named_rates(request["question"], rows)
            and any(
                g.part == displayed_subject and {"compare", "owner", "arrange"} & set(g.tasks)
                for g in plan.goals
            ),
            "请核对当前展示范围与本次问题。",
        )
        group = [r for r in rows if r["code"] in members]
        require(len(group) == len(members))
    if single:
        require(not group and single in matching, "点名对象与筛选范围不符。")
        matching = [single]
    if group:
        require(all(row in matching for row in group), "指定回价与筛选条件冲突。")
        matching = sorted(
            group,
            key=lambda r: (
                not r["eligible"],
                Decimal(r.get(plan.sort) or 0) if r["eligible"] else r["code"],
            ),
        )
    comparison = rows if answer_all else matching
    focus = []
    for code in dict.fromkeys(plan.codes):
        matches = [r for r in rows if r["code"] == code]
        require(len(matches) == 1, "回价编号不存在或有歧义。")
        focus.extend(matches)
    if single:
        require(not focus or focus == matching, "展示范围与点名不一致。")
        focus = [single]
    if highlights:
        require(all(row in matching for row in highlights), "突出项不在指定的回价范围内。")
        focus = highlights
    elif group and len(focus) > 1:
        focus = []
    keep_draft = "keep_draft" in tasks
    wants_draft = "prefill" in tasks and not keep_draft
    if ignored_filter and wants_draft:
        gaps.append("无法单独核实筛选范围，未预填。请明确筛选后再核对目标。")
    draft = plan if wants_draft and isinstance(plan, Proposal) else None
    if draft and re.search(
        r"(?:不要|别|禁止|勿|不准|不许|无需|先不|不需要)\s*(?:再|帮我|给我)?(?:预?填|按|修改|改动|编辑|更改|动草稿)",
        request["question"],
    ):
        gaps.append("预填与原话中的限制可能冲突，保留原编辑。")
    target = draft_target(draft, request["question"], rows, focus) if draft else None
    tab = "compare" if wants_draft and "compare" in facts["tabs"] else plan.tab
    if tasks & {"compare", "prefill", "arrange"} and tab == "summary" and "compare" in facts["tabs"]:
        tab = "compare"
    if tab not in facts["tabs"]:
        gaps.append("当前岗位无权打开要求的页面。")
        tab = "summary"
    layout = None
    current = None
    shown = []
    if tab == "compare":
        # The code column already includes the supplier label.
        cols = list(dict.fromkeys(["code", *(k for k in plan.columns if k != "supplier")]))
        require(len(cols) <= 6)
        layout = {
            "columns": cols,
            "scope": scope,
            "only": single["code"] if single else None,
            "members": [r["code"] for r in matching] if group else [],
            "sort": plan.sort,
            "panels": list(dict.fromkeys(["offers", *plan.panels])),
        }
        shown = matching
        require(all(r in shown for r in focus), "所选方案不在本次范围内。")
        if shown:
            old_link = held["link"] if held else (prior or {}).get("link")
            previous = [r for r in shown if r["link"] == old_link] if "readback" in tasks else []
            current = (
                focus
                or previous
                or sorted(shown, key=lambda r: (not r["eligible"], float(r.get(plan.sort) or 0)))
            )[0]
        elif rows:
            layout["panels"] = ["offers"]
        else:
            layout = None
    if draft and draft.sale is not None:
        text = request["question"]
        for r in rows:
            text = code_token(r["code"]).sub(" ", text)
        text = re.sub(r"(?<![a-z0-9_-])usd(?=\d)", " ", text, flags=re.I)
        numbers = re.findall(
            r"(?<![a-zA-Z0-9_.-])\d{1,10}(?:\.\d+)?(?![\d.]|\s*(?:kg|千克|公斤|箱|天|小时|方|%|人民币|元|欧元))",
            text,
            re.I,
        )
        require(
            any(Decimal(x) == Decimal(draft.sale) > 0 for x in numbers),
            "不能代填用户未明确给出的金额。",
        )
    work = held
    if wants_draft:
        if held:
            gaps.append("保留手中编辑内容。如需换方案，请先清空预填。")
        elif draft is None or not can_edit(a, q):
            gaps.append("请由当前主责销售或主管核对草稿。")
        elif target is None:
            gaps.append("尚未预填，请明确要预填的唯一方案编号。")
        elif draft.sale is None:
            gaps.append("请明确本次预填的美元售价，未取采购成本代填。")
        elif not target["checked"] or tab != "compare" or target not in shown:
            gaps.append("目标方案不在本次比选中或尚未核价，未预填。")
        elif not gaps:
            current = target
            if not highlights and target not in focus:
                focus.append(target)
            work = {
                "link": target["link"],
                "sale": f"{Decimal(draft.sale):.2f}" if draft.sale else "",
                "valid_before": "",
                "reason": "",
            }
    scoped = named_rates(
        " ".join(g.part for g in plan.goals if {"open", "arrange", "changes"} & set(g.tasks)), rows
    )
    asked = named_rates(" ".join(g.part for g in plan.goals if "open" in g.tasks), rows)
    selected_draft = draft_focus(facts, asked or scoped, plan) if tab == "drafts" else None
    if tab == "drafts" and scoped and not selected_draft:
        gaps.append("点名方案没有可核对的草稿。")
        tab = "summary"
    # Do not silently fall back to an unrelated linked letter for a pending amendment.
    pending = None
    source = (
        focus[0]["link"]
        if focus
        else next((d["id"] for d in reversed(facts["docs"]) if d["category"] == "client"), None)
    )
    waiting = any(h.get("intake") for h in q["holds"])
    if waiting and not focus and ("source" in tasks or tab == "sources"):
        pending = facts.get("pending")
        source = pending["id"] if pending else None
        if not source:
            gaps.append("待核来件没有唯一可见的原文片段，请由本票负责人到主动收件核实。")
            if tab == "sources":
                tab = "summary"
    origin = source if tab == "sources" else None
    if tab == "sources" and not origin:
        gaps.append("当前没有可定位的原件。")
    view = View(
        tab=tab,
        layout=layout,
        link=current["link"] if current else None,
        marked=[r["link"] for r in focus] if layout else [],
        origin=origin,
        fragment=pending["fragment"] if pending and origin else None,
        draft=selected_draft,
        working=work,
    )
    checked = validate(a, facts, view.model_dump(mode="json"))
    cards = []
    compared = {}
    operations = {}
    if keep_draft:
        operations["prefill"] = "keep_draft"
    if tab != "compare":
        # Only the comparison has a customizable table. Other tabs use their own return link.
        operations["arrange"] = "open"
    prior_subject = []
    for intent in plan.goals:
        entries = [operations.get(t, t) for t in intent.tasks]
        if intent.part == displayed_subject and "arrange" in entries:
            # A request for columns is also a read of the rows it refers to.
            entries.append("compare")
            if "checked_by" in plan.columns and "owner" not in tasks:
                entries.append("owner")
        for task in dict.fromkeys(entries):
            if task == "unsupported" and len(set(intent.tasks)) > 1:
                continue
            # A highlight or a draft must not silently narrow another question.
            subjects = focus
            if task in {"compare", "owner"}:
                named = named_rates(intent.part, rows)
                if _ALL_ROWS.search(intent.part) and group:
                    subjects = rows
                    prior_subject = []
                elif named:
                    subjects = named
                    prior_subject = named if len(named) == 1 else []
                elif group:
                    subjects = prior_subject or comparison
                else:
                    subjects = comparison if task == "compare" or single else rows
            if task == "compare":
                if ignored_filter:
                    subjects = rows
                for rate in subjects:
                    compared[rate["link"]] = rate
            if task == "changes":
                subjects = (
                    [] if _ALL_ROWS.search(intent.part) else named_rates(intent.part, rows) or scoped
                )
            if task == "arrange":
                if layout:
                    order = {"cost": "总成本", "days": "预计天数"}[layout["sort"]]
                    pointer = f"当前查看 {current['code']}" if current else "未选中任何行"
                    lines = [f"比选显示 {len(shown)} 份，按{order}排序，{pointer}。"]
                else:
                    lines = ["当前没有可用的比选表。"]
                destination = "compare" if "compare" in facts["tabs"] else None
            else:
                lines, destination = explain(task, a, facts, subjects, work)
            if task == "compare" and ignored_filter and "compare" in facts["tabs"]:
                lines.insert(0, "未找到独立的行筛选要求，未应用筛选。以下核对本票全部回价。")
            if task == "open":
                destination = tab
            if task == "source" and waiting and not focus:
                if pending:
                    lines = [
                        f"待核补件指向 {reference}，未替换正式值。",
                        pending["subject"] + " · " + pending["fragment"]["sha"][:12],
                        "原文「" + pending["quote"] + "」",
                    ]
                else:
                    destination = None
                    lines = ["有未关联来件，无法唯一定位当前可见的原文。"]
            cards.append(
                {
                    "part": intent.part,
                    "kind": task,
                    "lines": lines,
                    "tab": destination,
                    "origin": source if task == "source" else origin if task == "open" else None,
                    **({"draft": selected_draft} if destination == "drafts" and selected_draft else {}),
                }
            )
    references = comparison_sources(facts, compared.values()) if compared else []
    if references:
        for card in cards:
            if card["kind"] == "source" and any(r["origin"] == card["origin"] for r in references):
                card.update(lines=["比选依据按来源列在下方，可直接打开原件。"], tab=None, origin=None)
    return {
        "cards": cards,
        "references": references,
        "view": checked,
        "unanswered": gaps,
        "business": "仅查看和预填，未办理或外发。",
    }


def explain(task, a, facts, focus, work):
    q = facts["q"]
    can_compare = "compare" in facts["tabs"]
    if task == "open":
        return [f"{q['reference']} · {q['route']} · {q['cargo']}，{q['gross_kg']} kg"], "summary"
    if task == "owner":
        lines = [
            f"对客由 {q['owner']} 负责。" + (f"待 {q['pending']} 明确接手。" if q["pending"] else ""),
            "下次答复 " + (q["promise_due"] or q["due_at"])[:16].replace("T", " ") + " 上海",
        ]
        if can_compare:
            checked = [
                f"{r['code']} · {r['checked_by']}"
                for r in focus or facts["rates"]
                if r.get("checked_by")
            ]
            lines.append(
                "采购核价经办人　" + "，".join(checked)
                if checked
                else f"暂无有效核价，由 {q['owner']} 跟进采购核实。"
            )
        return lines, "history"
    if task == "follow":
        waits = facts["due"]
        return [f"{a.name} · {facts['day']} 上海 · 今日到期及逾期 {len(waits)} 票"] + [
            f"{r['reference']} · {r['time'][:16].replace('T', ' ')} · {r['owner']}" for r in waits
        ], "summary"
    if task == "how":
        lines = [
            "打开采购比选，点具体方案，核对有效期、费用和原件。采购核价后由销售起草。"
            if can_compare
            else "请采购核对回价，当前岗位无比选权限。",
            "此阶段只支持已有回价。要向供应商询价，交采购通过获准渠道另行联系，收到后在原件页关联。",
        ]
        return lines, "compare" if can_compare else "sources"
    if task == "no_execution":
        return ["本次未选用、未派办、未正式报价或外发。决定由你保留。"], None
    if task == "keep_draft":
        return ["本次未改动编辑内容，未选用、未派办、未正式报价或外发。"], None
    if task == "source":
        matches = [
            m
            for m in facts["docs"]
            if (m["id"] == focus[0]["link"] if focus else m["category"] == "client")
        ]
        return (
            [matches[-1]["filename"] + " · " + matches[-1]["sha"][:12]] if matches else ["尚无原件。"]
        ), "sources"
    if task == "unsupported":
        return ["此项尚未核实，请交由 " + q["owner"] + " 处理。"], None
    if not can_compare:
        return ["当前岗位没有查看本票采购及草稿的权限。"], None
    condition = {
        "clarify": "中转限制待客户澄清",
        "no_transfer": "全程禁止中转",
        "prefer_direct": "直达优先，允许中转",
    }.get(q["transfer_policy"], "客户中转要求待核")
    notes = dict.fromkeys(h["clarification"].rstrip("。") for h in q["holds"] if h.get("clarification"))
    if any(h.get("notes", {}).get("preference") for h in q["holds"]):
        condition = "中转限制待客户澄清"
    if notes:
        condition += "。" + "。".join(notes)
    if task == "compare":
        label = "本次范围共" if len(focus) != len(facts["rates"]) else "共"
        lines = [f"{condition}。{label} {len(focus)} 份，{sum(r['eligible'] for r in focus)} 份可核价。"]
        for r in focus:
            verdict = (
                ("已选用" if r["selected"] else "已核价" if r["checked"] else "可核价")
                if r["eligible"]
                else r["transfer_pending"] or "暂不可用"
            )
            detail = (
                f"USD {r['cost']} · {r['days']} 天 · {r['transfer']}"
                if r["eligible"]
                else "、".join(r["issues"])
            )
            lines.append(f"{r['supplier']} {r['code']} · {verdict} · {detail}")
        return lines, "compare"
    if task == "changes":
        current = [
            f"{q['reference']} · {condition}。毛重 {q['gross_kg']} kg，要求版本 {q['basis']}，待核变动 {len(q['holds'])} 项。"
        ]
        for d in facts["drafts"]:
            if focus and not any(r["link"] == d["link"] for r in focus):
                continue
            state = "当前有效" if d["current"] else "历史不可沿用"
            current.append(
                f"{d['code']} 第 {d['sequence']} 版 · {state} · 采购 {d['cost']} · 预计毛利 USD {d['profit']}"
            )
            if diff := d["delta"]:
                current.append(
                    f"{d['code']} 第 {d['sequence']} 版较上一版 · USD "
                    f"成本变化 {Decimal(diff['cost']):+.2f} · 预计毛利变化 {Decimal(diff['profit']):+.2f}"
                )
        if len(current) == 1:
            current.append("没有可核对的草稿。")
        return current, "drafts"
    if not work:
        return ["暂无预填。请指定一份已核价的回价，由主责销售或主管核对。"], "compare"
    code = next(r["code"] for r in facts["rates"] if r["link"] == work["link"])
    return [
        f"{code} 编辑中 · 售价 USD {work['sale'] or '待填'} · 有效期 {work['valid_before'] or '待填'}",
        "尚未保存为业务草稿。",
    ], "compare"
