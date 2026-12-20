# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
import uuid
from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone

from core.models import Event
from dev.scenario import seed, intake, act, attach
from .test_inquiry import session, post


class Proposals(TestCase):
    def setUp(self):
        self.people = seed()
        self.su = self.people["su"]
        self.c = session(self.su)
        self.q = act(self.su, "inquiry.register", intake())["object"]

    def begin(self, index=1):
        self.link = attach(self.su, self.q, index)["object"]
        self.data = {"key": str(uuid.uuid4()), "intent": "extract", "inquiry": self.q, "link": self.link}
        return post(self.c, "assist", **self.data).json()

    @override_settings(GX_HIDDEN=set())
    def test_conflict_is_visible_even_when_model_misses_it(self):
        from runtime.assistance import work_once
        from acceptance.doubles import Reply

        r = self.begin(13)
        self.assertEqual(r["state"], "queued")
        self.assertEqual(r["id"], post(self.c, "assist", **self.data).json()["id"])
        core = Reply(
            {
                "items": [
                    {"field": "gross_kg", "source": "body", "value": "120", "quote": "毛重 120 kg"},
                    {"field": "volume_cbm", "source": "body", "value": "2.75", "quote": "虚构引用"},
                ]
            }
        )
        previous = Event.objects.count()
        self.assertTrue(work_once(core))
        self.assertFalse(work_once(core))
        self.assertEqual(core.calls, 1)
        self.assertNotIn("采购", core.last)
        result = post(self.c, "progress", id=r["id"]).json()
        self.assertEqual(result["state"], "ready")
        self.assertIn("gross_kg", result["result"]["conflicts"])
        self.assertEqual(result["result"]["items"][0]["source"], "body")
        self.assertEqual(len(result["result"]["invalid"]), 1)
        self.assertEqual(result["invocation"]["core"], "controlled")
        self.assertEqual(result["invocation"]["tokens"], 0)
        self.assertEqual(Event.objects.count(), previous)
        self.assertEqual(post(session(self.people["b"]), "progress", id=r["id"]).status_code, 404)
        act(self.su, "mail.unlink", {"id": self.link, "version": 1, "reason": "错挂"})
        stale = post(self.c, "progress", id=r["id"]).json()
        self.assertEqual(stale["state"], "stale")
        self.assertNotIn("result", stale)

    def test_disabled_actor_cannot_retry(self):
        from runtime.assistance import work_once
        from acceptance.doubles import Reply

        r = self.begin()
        act(
            self.people["chen"],
            "team.suspend",
            {"member": self.su.id, "substitute": self.people["chen"].id, "reason": "离岗"},
        )
        core = Reply({})
        work_once(core)
        self.assertEqual(core.calls, 0)
        self.assertEqual(post(self.c, "progress", id=r["id"]).status_code, 403)

    def test_model_off_and_unknown_delivery(self):
        from core.models import Run
        from runtime.assistance import work_once
        from acceptance.doubles import Reply

        r = self.begin()
        core = Reply(TimeoutError())
        work_once(core)
        self.assertEqual(post(self.c, "progress", id=r["id"]).json()["state"], "failed")
        r = post(self.c, "assist", **(self.data | {"key": "new"})).json()
        Run.objects.filter(pk=r["id"]).update(
            state="running", started=timezone.now() - timedelta(minutes=9)
        )
        work_once(core)
        self.assertEqual(post(self.c, "progress", id=r["id"]).json()["state"], "unknown")
        self.assertEqual(core.calls, 1)
        self.assertEqual(post(self.c, "query", topic="mail", object=self.q).json()["total"], 1)
