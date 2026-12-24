# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from django.conf import settings
from django.http import JsonResponse
from django.urls import path, re_path
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.generic import TemplateView

from .api import call, download

home = never_cache(ensure_csrf_cookie(TemplateView.as_view(template_name="home.html")))


def ready(request):
    # Deployment identity only. Actual channel freshness belongs to the authorized coverage view.
    if settings.GX_INBOX_CONFIGURED:
        return JsonResponse({"stage": "M1", "channel": "imap-configured"})
    return JsonResponse({"stage": "R0", "channel": "offline"})


urlpatterns = [
    path("ready/", ready),
    path("api/intake-original/<uuid:pk>/<int:position>", download, {"incoming": True}),
    path("api/original/<uuid:pk>/<int:position>", download),
    path("api/<str:endpoint>", call),
    path("api/actions/<str:name>/<str:mode>", call),
    re_path(r"^decisions(?:/[a-f0-9-]{36})?/?$", home),
    re_path(r"^inbox(?:/[a-f0-9-]{36})?/?$", home),
    re_path(r"^(?:inquiries(?:/[a-f0-9-]{36})?/?)?$", home),
]
