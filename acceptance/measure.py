# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Local P03 exercise, only a fresh Unix-socket training database. No external requests."""

from concurrent.futures import ThreadPoolExecutor
from math import ceil
from pathlib import Path
import json
import os
import subprocess
import sys
from threading import Barrier
from time import monotonic, sleep

from dev.isolated import cluster


def p95(values):
    return round(sorted(values)[ceil(0.95 * len(values)) - 1] * 1000, 2)


def measure():
    from django.db import connections
    from dev.scenario import act, seed, intake, clock
    from core.models import Dispatch, Followup, Event, Receipt, Member
    from modules.inquiry.models import Inquiry
    from acceptance.test_inquiry import session, post

    users = seed()
    data = intake() | {"to": None}
    for n in range(100):
        act(users["su"], "inquiry.register", data | {"reference": f"LOAD-{n}"})
    barrier = Barrier(2, timeout=20)

    def run(user):
        try:
            client = session(users[user])
            assert post(client, "query", topic="inquiry").json()["total"] == 100
            samples = []
            for n in range(30):
                payload = data | {"reference": f"RUN-{user}-{n}"}
                key = f"{user}-{n}"
                barrier.wait()
                t0 = monotonic()
                ticket = post(client, "actions/inquiry.register/preview", data=payload).json()["ticket"]
                result = post(
                    client, "actions/inquiry.register/commit", data=payload, key=key, ticket=ticket
                ).json()
                t1 = monotonic()
                query = post(client, "query", topic="inquiry").json()
                t2 = monotonic()
                assert any(x["id"] == result["object"] for x in query["rows"])
                samples.append([t1 - t0, t2 - t1])
            return samples, result, ticket
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as workers:
        outputs = list(workers.map(run, ["su", "lin"]))
    assert Inquiry.objects.filter(team_id="SHA-A").count() == 160
    before = Receipt.objects.count()
    clock("11:01", advance=True)
    team = "SHA-A"
    start = monotonic()

    def worker():
        return subprocess.Popen([sys.executable, "manage.py", "work"], stdout=subprocess.DEVNULL)

    proc = worker()
    try:
        while not Followup.objects.filter(team_id=team).exists():
            assert proc.poll() is None and monotonic() - start < 55
            sleep(0.008)
        first = monotonic() - start
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()
    interrupted = monotonic()
    pending = Dispatch.objects.filter(delivered_at=None).count()
    assert pending > 0, "No pending work at interruption"
    proc = worker()
    try:
        while Dispatch.objects.filter(delivered_at=None).exists():
            assert proc.poll() is None and monotonic() - interrupted < 60
            sleep(0.04)
        client = session(users["lin"])
        reference = data | {"reference": "RUN-lin-29"}
        replay = post(
            client, "actions/inquiry.register/commit", data=reference, key="lin-29", ticket=outputs[1][2]
        ).json()
        assert replay == outputs[1][1]
        assert Receipt.objects.count() == before
        assert Followup.objects.filter(team_id=team).count() == 160
        assert Event.objects.filter(team_id=team, kind="inquiry").count() == 160
        followups = set(
            Followup.objects.filter(team_id=team).values_list("inquiry", "version", "owner_id", "due_at")
        )
        assert followups == set(
            Inquiry.objects.filter(team_id=team).values_list("pk", "version", "owner_id", "due_at")
        )
        recovery = monotonic() - interrupted
    finally:
        proc.terminate()
        proc.wait(timeout=10)
    results = [pair for samples, _, _ in outputs for pair in samples]
    result = {
        "head": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "method": "Django client over PostgreSQL, includes preview and confirmation, excludes browser and network",
        "members": Member.objects.filter(team_id=team).count(),
        "concurrent": 2,
        "warm": 100,
        "sample_count": len(results),
        "register_p95_ms": p95([v[0] for v in results]),
        "query_all_p95_ms": p95([v[1] for v in results]),
        "first_followup_seconds": round(first, 3),
        "pending_at_interruption": pending,
        "restart_to_verified_seconds": round(recovery, 3),
        "confirmed_inquiries": 160,
        "matched_followups": len(followups),
        "repeat_same_receipt": True,
        "samples_seconds": results,
    }
    print(json.dumps({k: v for k, v in result.items() if k != "samples_seconds"}, ensure_ascii=False))
    if path := os.environ.get("GX_MEASURE"):
        with Path(path).open("x") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
    assert (
        result["register_p95_ms"] < 2000
        and result["query_all_p95_ms"] < 2000
        and first < 60
        and recovery < 300
    )
    connections.close_all()


def main():
    if not __debug__:
        raise RuntimeError("Requires assertions")
    import django

    with cluster() as env:
        env["DJANGO_SETTINGS_MODULE"] = "gangxu.settings"
        subprocess.run(
            [sys.executable, "manage.py", "migrate", "--noinput", "--verbosity", "0"],
            env=env,
            check=True,
        )
        os.environ.update(env)
        django.setup()
        measure()


if __name__ == "__main__":
    main()
