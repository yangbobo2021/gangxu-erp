# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Local reference environment. No fallback to a workstation or production database."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SECRET_KEY = os.environ["GX_SESSION_SECRET"]
DEBUG = False
ALLOWED_HOSTS = ["127.0.0.1", "localhost", "testserver"]
TIME_ZONE = "Asia/Shanghai"
LANGUAGE_CODE = "zh-hans"
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
ROOT_URLCONF = "gangxu.urls"
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": "gangxu",
        "HOST": os.environ["GX_SOCKET"],
        "USER": "gx_runner",
        "PORT": 5432,
    }
}
INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.staticfiles",
    "gangxu",
    "core",
    "modules.inquiry",
    "modules.mailroom",
    "modules.parties",
    "modules.procurement",
    "modules.pricing",
    "web",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True}]
STATIC_URL = "/assets/"
# JSON carries at most one 2 MB synthetic RFC822 original as base64.
DATA_UPLOAD_MAX_MEMORY_SIZE = 3_000_000
SESSION_COOKIE_NAME = "gx_r0_sid"
CSRF_COOKIE_NAME = "gx_r0_csrf"
SESSION_COOKIE_SAMESITE = CSRF_COOKIE_SAMESITE = "Strict"

GX_SOURCE_DIR = ROOT / "acceptance" / "fixtures"
GX_BATCH_TEAM = "SHA-A"
GX_DISABLED_SOURCES = frozenset(os.environ.get("GX_DISABLED_SOURCES", "").split(",")) - {""}
GX_WORK_PAUSED = os.environ.get("GX_WORK_PAUSED") == "1"
GX_DRAFT_REVIEW_PAUSED = GX_WORK_PAUSED or os.environ.get("GX_DRAFT_REVIEW_PAUSED") == "1"
GX_INBOX_CONFIGURED = bool(os.environ.get("GX_INBOX"))
GX_HISTORICAL_REPLIES = frozenset()
# Separately approved, synthetic archived supplier rates only. No buyer mailbox connection.
GX_MR_RATES = os.environ.get("GX_TRAINING_RATES") == "synthetic-dec29"
GX_RATE_FILES = frozenset({"MR-A.eml", "MR-B.eml", "MR-C.eml", "MR-B-proof.eml"})
GX_DOMAIN = "cypress-forwarding.example"
GX_BUY_MAILBOX = "rates@cypress-forwarding.example"
GX_HIDDEN = {"13-alternative-input.eml", "14-alternative-A.eml", "15-preference.eml", "16-wording.eml"}
GX_MAIL_BATCH = {
    Path(name).name: sha
    for line in (ROOT / "acceptance" / "fixtures.sha256").read_text().splitlines()
    for sha, name in [line.split("  ")]
    if name.endswith(".eml")
}
