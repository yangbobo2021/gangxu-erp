# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
import json

from django.contrib.auth import authenticate, login, logout
from django.http import HttpResponse, JsonResponse
from django.utils.http import content_disposition_header
from django.views.decorators.http import require_GET
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST
from pydantic import ValidationError

from runtime.operations import principal
from core.contracts import Problem, found
from runtime import operations, assistance, cowork, workspace, inbox, notices, preparation


def error(problem):
    return JsonResponse({"error": problem.code, "detail": problem.message}, status=problem.status)


@never_cache
@require_GET
def download(request, pk, position, incoming=False):
    try:
        with principal(request.user) as actor:
            fetch = inbox.original if incoming else operations.original
            raw, name, sha = fetch(actor, pk, position)
        response = HttpResponse(raw, content_type="application/octet-stream")
        response["Content-Disposition"] = content_disposition_header(True, name)
        response["X-Content-SHA256"] = sha
        return response
    except Problem as exc:
        return error(exc)


@never_cache
@require_POST
def call(request, endpoint=None, name=None, mode=None):
    try:
        body = json.loads(request.body)
        if not isinstance(body, dict):
            raise ValueError()
        if endpoint == "login":
            user = authenticate(
                request, username=str(body.get("username", "")), password=str(body.get("password", ""))
            )
            if user is None:
                raise Problem("请核对账号和本次演练口令。", 401, "login_failed")
            with principal(user) as actor:
                login(request, user)
                return JsonResponse(operations.identity(actor))
        if endpoint == "logout":
            logout(request)
            return JsonResponse({"ok": True})
        if not request.user.is_authenticated:
            raise Problem("请先登录。", 401, "login_required")
        with principal(request.user) as actor:
            if name and mode in ("preview", "commit"):
                return JsonResponse(operations.execute(actor, name, mode, body))
            handlers = {
                "assist": assistance.start,
                "prepare": preparation.start,
                "preparation": preparation.progress,
                "prepared": preparation.latest,
                "takeover": preparation.stop,
                "workspace": cowork.resume,
                "page": workspace.page,
                "board": workspace.board,
                "notices": notices.list_work,
                "inbox": workspace.intake,
                "sync": cowork.sync,
                "land": cowork.land,
                "extractions": assistance.extractions,
                "progress": assistance.progress,
                "activity": assistance.activity,
                "stop": assistance.stop,
                "arrive": assistance.arrive,
                "catalog": operations.catalog,
                "export": operations.query,
                "query": operations.query,
                "observations": operations.observations,
                "events": operations.events,
                "me": lambda a, b: operations.identity(a),
            }
            handler = found(handlers.get(endpoint))
            return JsonResponse(handler(actor, body))
    except Problem as exc:
        return error(exc)
    except ValidationError as exc:
        keys = ", ".join(str(e["loc"][0]) for e in exc.errors()[:4] if e["loc"])
        return error(Problem("请核对输入字段 " + keys, 422, "invalid"))
    except (TypeError, ValueError, UnicodeDecodeError):
        return error(Problem("请求格式无效。", 400, "invalid"))
