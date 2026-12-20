# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
import json
from concurrent.futures import ThreadPoolExecutor

from django.db import connections
from django.test import Client, TestCase, TransactionTestCase


def post(client, url, **body):
    return client.post(
        "/api/" + url, json.dumps(body, ensure_ascii=False), content_type="application/json"
    )


def send(client, name, data, key, *, status=200):
    def call(path, **kwargs):
        return post(client, f"actions/{name}/{path}", data=data, **kwargs)

    preview = call("preview")
    if preview.status_code != 200:
        raise AssertionError((preview.status_code, preview.content[:600]))
    result = call("commit", key=key, ticket=preview.json()["ticket"])
    if result.status_code != status:
        raise AssertionError((name, result.status_code, result.content[:600]))
    return result.json()


def session(user):
    c = Client()
    c.force_login(user.user)
    return c


class Registration(TestCase):
    def test_no_anonymous_inquiry_read(self):
        self.assertEqual(post(self.client, "query", topic="inquiry").status_code, 401)

    def setUp(self):
        from dev.scenario import seed, intake

        self.people = seed()
        self.payload = intake()
        self.c = session(self.people["su"])

    def test_register_replay_and_isolation(self):
        from core.models import Event
        from modules.inquiry.models import Inquiry

        second = Inquiry.objects.values().get(team_id="SHA-B")
        ticket = post(self.c, "actions/inquiry.register/preview", data=self.payload).json()["ticket"]
        self.assertFalse(Inquiry.objects.filter(team_id="SHA-A").exists())

        def commit(**kw):
            return post(
                self.c,
                "actions/inquiry.register/commit",
                key="first-001",
                ticket=ticket,
                data=self.payload | kw,
            )

        first = commit().json()
        self.assertEqual(first, commit().json())
        self.assertEqual(commit(gross_kg="220").status_code, 409)
        self.assertEqual(Event.objects.filter(team_id="SHA-A").count(), 1)
        q = Inquiry.objects.get(team_id="SHA-A")
        self.assertEqual(q.owner_id, self.people["su"].pk)
        self.assertEqual(q.pending_id, self.people["lin"].pk)
        self.assertEqual((q.registered_at - q.received_at).seconds, 90 * 60)
        self.assertEqual(str(q.pk), first["object"])
        other = session(self.people["b"])
        for client, target in [(self.c, second["id"]), (other, q.pk)]:
            for obj in (str(target), "00000000-0000-4000-8000-000000000000"):
                self.assertEqual(post(client, "query", topic="inquiry", object=obj).status_code, 404)
                self.assertEqual(post(client, "events", kind="inquiry", object=obj).status_code, 404)
                self.assertEqual(
                    post(
                        client,
                        "actions/inquiry.correct/preview",
                        data={
                            "id": obj,
                            "version": 1,
                            "gross_kg": "155",
                            "reason": "核实改重",
                            "source": "更正",
                        },
                    ).status_code,
                    404,
                )
        self.assertEqual(Inquiry.objects.values().get(team_id="SHA-B"), second)
        forbidden = session(self.people["xu"])
        self.assertEqual(post(forbidden, "query", topic="inquiry").status_code, 403)
        self.assertEqual(
            post(forbidden, "actions/inquiry.register/preview", data=self.payload).status_code, 403
        )

    def test_decline_accept_correct_and_revoke(self):
        from modules.inquiry.models import Inquiry
        from core.models import Event
        from dev.scenario import clock

        who = self.people
        uid = send(self.c, "inquiry.register", self.payload, "reg")["object"]
        lin = session(who["lin"])
        boss = session(who["chen"])

        def op(client, name, version, **kw):
            return send(
                client,
                "inquiry." + name,
                {"id": uid, "version": version, "reason": "核对来件", **kw},
                name,
            )

        def check(owner, version):
            q = Inquiry.objects.get(pk=uid)
            self.assertEqual(q.version, version)
            self.assertEqual(q.owner_id, who[owner].pk)
            self.assertEqual(q.due_at, clock("11:00"))

        check("su", 1)
        op(lin, "decline", 1)
        check("su", 2)
        op(self.c, "assign", 2, to=who["lin"].pk)
        check("su", 3)
        clock("10:35", advance=True)
        op(lin, "accept", 3)
        check("lin", 4)
        data = {
            "id": uid,
            "version": 4,
            "source": "客户口头更正",
            "reason": "电话复核",
            "gross_kg": "245",
        }
        pending = post(lin, "actions/inquiry.correct/preview", data=data).json()["ticket"]
        send(lin, "inquiry.correct", data, "change")
        self.assertEqual(
            post(
                lin, "actions/inquiry.correct/commit", ticket=pending, data=data, key="stale"
            ).status_code,
            409,
        )
        check("lin", 5)
        change = Event.objects.get(team_id="SHA-A", version=5, kind="inquiry")
        self.assertEqual([float(d["gross_kg"]) for d in (change.before, change.after)], [120, 245])
        self.assertEqual(change.reason, "电话复核")
        self.assertEqual(change.actor_id, who["lin"].pk)
        revoke = {"member": who["lin"].pk, "substitute": who["su"].pk, "reason": "离岗替补"}
        self.assertEqual(
            post(
                boss, "actions/team.suspend/preview", data=revoke | {"substitute": who["b"].pk}
            ).status_code,
            404,
        )
        send(boss, "team.suspend", revoke, "replace")
        check("su", 6)
        self.assertEqual(post(lin, "query", topic="inquiry").status_code, 403)
        self.assertEqual(
            post(
                lin, "actions/inquiry.correct/commit", ticket=pending, data=data, key="change"
            ).status_code,
            403,
        )
        trail = post(self.c, "events", kind="inquiry", object=uid).json()["events"]
        self.assertEqual([row["version"] for row in trail], list(range(1, 7)))
        self.assertEqual(trail[3]["at"], clock("10:35").isoformat())
        self.assertEqual(trail[-1]["after"]["owner"], "苏禾")


class ConflictingWriters(TransactionTestCase):
    def test_same_key_double_submit_and_two_accepts(self):
        from dev.scenario import seed, intake
        from modules.inquiry.models import Inquiry

        people = seed()

        def together(actor, name, data, keys):
            clients = [session(people[actor]) for _ in keys]
            ticket = post(clients[0], f"actions/{name}/preview", data=data).json()["ticket"]

            def write(args):
                try:
                    client, key = args
                    return post(client, f"actions/{name}/commit", ticket=ticket, key=key, data=data)
                finally:
                    connections.close_all()

            with ThreadPoolExecutor(max_workers=2) as pool:
                return list(pool.map(write, zip(clients, keys)))

        first, again = together("su", "inquiry.register", intake(), ["identical"] * 2)
        self.assertEqual((first.status_code, again.status_code), (200, 200))
        self.assertEqual(first.json(), again.json())
        uid = first.json()["object"]
        replies = together(
            "lin",
            "inquiry.accept",
            {"id": uid, "version": 1, "reason": "接手"},
            ["device-a", "device-b"],
        )
        self.assertEqual(sorted(r.status_code for r in replies), [200, 409])
        self.assertEqual(Inquiry.objects.get(pk=uid).version, 2)
