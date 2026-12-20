# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""One invocation, one temporary PostgreSQL cluster with private Unix sockets only."""

import os
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def cluster():
    bindir = Path(subprocess.check_output(["pg_config", "--bindir"], text=True).strip())
    if not (bindir / "initdb").is_file():
        raise SystemExit("PostgreSQL server binaries are required on PATH")
    env = {k: v for k, v in os.environ.items() if not k.startswith("PG")}
    root = Path(tempfile.mkdtemp(prefix="gx-", dir="/tmp"))
    data = root / "data"
    env.update(GX_SOCKET=str(root), GX_SESSION_SECRET=secrets.token_urlsafe(48))

    def pg(name, *args):
        subprocess.run([bindir / name, *args], check=True, env=env, stdout=subprocess.DEVNULL)

    try:
        pg(
            "initdb",
            "-D",
            data,
            "-U",
            "gx_runner",
            "--auth-local=trust",
            "--auth-host=reject",
            "--locale=C",
            "--encoding=UTF8",
            "--no-sync",
        )
        pg(
            "pg_ctl",
            "-D",
            data,
            "-l",
            root / "db.log",
            "-o",
            f"-c listen_addresses='' -k {root} -c unix_socket_permissions=0700",
            "-w",
            "start",
        )
        pg("createdb", "-h", root, "-U", "gx_runner", "gangxu")
        print("PostgreSQL · isolated", root, flush=True)
        yield env
    finally:
        if (data / "postmaster.pid").exists():
            pg("pg_ctl", "-D", data, "-m", "fast", "-w", "stop")
        shutil.rmtree(root)
        print("PostgreSQL · removed", root, flush=True)


def run(*commands):
    with cluster() as env:
        for command in commands:
            worker = None
            if command[:2] == ["manage.py", "runserver"]:
                worker = subprocess.Popen([sys.executable, "manage.py", "work"], env=env)
            process = subprocess.Popen([sys.executable, *command], env=env)
            try:
                status = process.wait()
                if status:
                    raise SystemExit(status)
            finally:
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=10)
                if worker and worker.poll() is None:
                    worker.terminate()
                    worker.wait(timeout=10)


def shutdown(signum, frame):
    raise SystemExit(128 + signum)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, shutdown)
    migrate = ["manage.py", "migrate", "--noinput", "--verbosity", "0"]
    mode, *extra = sys.argv[1:] or ["check"]
    if mode == "check":
        run(
            migrate,
            ["manage.py", "check"],
            ["manage.py", "migrate", "--check"],
            ["manage.py", "makemigrations", "--check", "--dry-run"],
            [
                "manage.py",
                "test",
                "--noinput",
                *(["--testrunner=dev.runner.Recorded"] if os.environ.get("GX_COLLECTION") else []),
                *(extra or ["acceptance"]),
            ],
        )
    elif mode == "serve":
        port = int(extra[0]) if extra else 8136
        run(
            migrate,
            ["manage.py", "practice", extra[1] if len(extra) > 1 else "drafts"],
            ["manage.py", "runserver", f"127.0.0.1:{port}", "--noreload", "--insecure"],
        )
    elif mode == "manage":
        run(migrate, ["manage.py", *extra])
    else:
        raise SystemExit("check [test...] | serve [port] | manage <command>")
