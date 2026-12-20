# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from hashlib import sha256
from django.test import TestCase

from core.contracts import Problem
from dev.scenario import FIXTURES, act, clock, intake, seed
from .test_inquiry import post, session


class Mailroom(TestCase):
    def setUp(self):
        self.people = seed()
        self.su = self.people["su"]
        self.uid = act(self.su, "inquiry.register", intake())["object"]
        self.other = act(
            self.su,
            "inquiry.register",
            intake()
            | {
                "reference": "LC-185",
                "gross_kg": "60",
                "boxes": 6,
                "volume_cbm": "0.48",
                "source": "05-LC185.eml",
                "to": None,
            },
        )["object"]
        self.c = session(self.su)

    def add(self, n, obj=None, who=None):
        from dev.scenario import attach

        return attach(who or self.su, obj or self.uid, n)

    def test_forwarded_sources_and_relink(self):
        from modules.mailroom.models import Document
        from modules.inquiry.models import Inquiry

        for n in [4, 3, 1, 2]:
            self.add(n)
        with self.assertRaises(Problem):
            self.add(1)

        def rows(obj):
            return post(self.c, "query", topic="mail", object=obj).json()["rows"]

        docs = rows(self.uid)
        self.assertEqual(len(docs), 4)
        self.assertEqual(len({m["root"] for m in docs if m["category"] != "auto"}), 1)
        self.assertEqual([m["category"] for m in docs], ["client", "auto", "forward", "forward"])
        self.add(5, self.other)
        wrong = self.add(5)
        self.assertEqual(Document.objects.count(), 5)
        self.assertEqual(len(rows(self.uid)), 5)
        act(
            self.su,
            "mail.unlink",
            {"id": wrong["object"], "version": wrong["version"], "reason": "应归另票"},
        )
        self.assertEqual(len(rows(self.uid)), 4)
        self.assertEqual(len(rows(self.other)), 1)
        history = post(self.c, "events", kind="link", object=wrong["object"]).json()["events"]
        self.assertTrue(history[1]["before"]["active"])
        self.assertFalse(history[1]["after"]["active"])
        self.assertEqual(history[1]["actor"], "苏禾")
        self.assertEqual(Inquiry.objects.filter(team_id="SHA-A").count(), 2)

    def test_same_filename_different_bytes(self):
        self.add(1)
        with self.assertRaises(Problem):
            self.add(10)
        clock("11:30", advance=True)
        self.add(10)
        docs = post(self.c, "query", topic="mail", object=self.uid).json()["rows"]
        self.assertEqual(len(docs), 2)
        pdf, new_pdf = [m["parts"][0] for m in docs]
        self.assertEqual(pdf["name"], new_pdf["name"])
        self.assertNotEqual(pdf["sha"], new_pdf["sha"])
        self.assertIn("245", new_pdf["text"])

        def download(c, i):
            return c.get("/api/original/" + docs[0]["id"] + "/" + str(i))

        self.assertEqual(download(self.c, 0).content, (FIXTURES / "01-LC184.eml").read_bytes())
        self.assertEqual(download(self.c, 1).content, (FIXTURES / pdf["name"]).read_bytes())
        self.assertEqual(sha256(download(self.c, 1).content).hexdigest(), pdf["sha"])
        self.assertEqual(download(session(self.people["b"]), 1).status_code, 404)
        self.assertEqual(download(session(self.people["xu"]), 1).status_code, 403)

    def test_no_buying_original_in_operations(self):
        clock("11:20", advance=True)
        self.add(7, who=self.people["zhou"])
        op = session(self.people["tang"])
        self.assertEqual(post(op, "query", topic="mail", object=self.uid).json()["total"], 0)
        link = post(self.c, "query", topic="mail", object=self.uid).json()["rows"]
        self.assertEqual(link, [])
        link = post(session(self.people["zhou"]), "query", topic="mail", object=self.uid).json()["rows"][
            0
        ]
        self.assertEqual(op.get("/api/original/" + link["id"] + "/0").status_code, 404)
        self.assertEqual(post(op, "events", kind="link", object=link["id"]).status_code, 404)
