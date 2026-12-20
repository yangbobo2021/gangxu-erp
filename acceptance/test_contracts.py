# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from django.test import TestCase

from dev.checks import violations
from dev.scenario import act, seed, intake
from modules.inquiry.models import Inquiry
from runtime.discovery import TOPICS, validate
from runtime.operations import ACTIONS
from .test_inquiry import session, post


class Contracts(TestCase):
    def setUp(self):
        self.team = seed()
        self.c = session(self.team["su"])
        self.obj = act(self.team["su"], "inquiry.register", intake())["object"]

    def test_typed_catalog_and_projection(self):
        doc = post(self.c, "catalog").json()
        self.assertEqual(doc["contract"], "1.0")
        self.assertNotIn("team.suspend", doc["actions"])
        for name, action in doc["actions"].items():
            self.assertEqual(action["parameters"], ACTIONS[name].input.model_json_schema())
        self.assertEqual(post(session(self.team["xu"]), "catalog").json()["topics"], {})
        q = post(self.c, "query", topic="inquiry").json()
        self.assertEqual(set(q["rows"][0]), set(doc["topics"]["inquiry"]["fields"]))
        for op in ["query", "export"]:
            response = post(
                self.c,
                op,
                topic="inquiry",
                fields=["reference"],
                where={"owner": "苏禾"},
                group="pending",
            ).json()
            self.assertEqual(response["rows"], [{"reference": "LC-184"}])
            self.assertEqual(response["groups"], [{"value": "林悦", "count": 1}])
            self.assertEqual(response["missing"], {"reference": 0})
            for issue in ({"where": {"secret": True}}, {"fields": ["password"]}, {"group": "implicit"}):
                self.assertEqual(post(self.c, op, topic="inquiry", **issue).status_code, 403)
        self.assertEqual(post(self.c, "query", topic="inquiry", skip_unknown=True).status_code, 422)

    def test_transaction_including_receipt_and_event(self):
        from core.models import Receipt

        data = {"id": self.obj, "version": 1, "reason": "更正", "source": "电话复核", "gross_kg": "135"}
        ticket = post(self.c, "actions/inquiry.correct/preview", data=data).json()["ticket"]

        def commit(payload):
            return post(
                self.c, "actions/inquiry.correct/commit", key="same", ticket=ticket, data=payload
            )

        self.assertEqual(commit(data | {"gross_kg": "144"}).status_code, 409)
        with patch("core.access.Event.objects.create", side_effect=RuntimeError("event unavailable")):
            with self.assertRaises(RuntimeError):
                commit(data)
        self.assertFalse(Receipt.objects.filter(key="same").exists())
        self.assertEqual(Inquiry.objects.get(pk=self.obj).version, 1)
        self.assertEqual(commit(data).status_code, 200)

    def test_forbidden_edges_and_bad_reference(self):
        for path, source in [
            ("modules/inquiry/api.py", "from web import api"),
            ("modules/inquiry/domain.py", "from django.db import models"),
            ("runtime/wrong.py", "from modules.inquiry.models import Inquiry"),
            ("modules/inquiry/models.py", "import modules.other.models"),
            ("core/models.py", "import modules.inquiry.api"),
            ("other/migrations/0001_initial.py", "class Migration:pass"),
        ]:
            with self.subTest(path=path):
                self.assertTrue(violations(Path(path), source, {"core", "inquiry"}))
        broken = replace(TOPICS["inquiry"], actions=("gone.action",))
        with self.assertRaises(ValueError):
            validate({"inquiry": broken}, ACTIONS)
