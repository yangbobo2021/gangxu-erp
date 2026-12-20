# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from django.http import JsonResponse
from django.urls import path
from django.views.generic import TemplateView

urlpatterns = [
    path("ready/", lambda request: JsonResponse({"stage": "R0", "channel": "invalid-probe"})),
    path("", TemplateView.as_view(template_name="home.html")),
]
