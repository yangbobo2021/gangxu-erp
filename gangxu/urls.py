# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from django.urls import include, path

urlpatterns = [path("", include("web.urls"))]
