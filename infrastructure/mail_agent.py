# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Explicit per-original opt-in for fictional data. Never grant the model a folder or a service login."""

import json
from pathlib import Path
from uuid import uuid4

from .standard import Ledger, Standard, ensure, fingerprint


class BatchLedger(Ledger):
    """Keep the existing conservative cost guard and retain the last known transport state."""

    def __init__(self, path):
        super().__init__(path)
        self.scope = None
        self.usage = {}
        self.ref = {}
        self.tool = "propose_intake"
        self.limits = {}
        self.on_reserve = None

    def reserve(self, request_hash, size, tool, batch):
        ensure(self.scope and self.scope() and tool == self.tool and self.ref)
        number = super().reserve(request_hash, size, tool, batch)
        self.usage.update(request=number, billed="unknown")
        if self.on_reserve:
            self.on_reserve(dict(self.usage, tool=tool))
        return number

    def append(self, data):
        super().append(data | self.ref if data.get("type") == "reserve" else data)
        if data.get("type") == "response":
            self.usage.update({key: value for key, value in data.items() if key != "type"})
            self.usage["billed"] = "reported" if data.get("tokens") else "unknown"


class IntakeTransport:
    def __init__(self, config, team):
        self.path = Path(config).resolve(strict=True)
        self.team = team
        self.settings = self._load()
        self.ledger = BatchLedger(self.settings["ledger"])
        self.input_hash = None
        self.provider = Standard(self.settings["key_file"], self.ledger, self.allowed, uuid4().hex)

    def _load(self):
        ensure(self.path.stat().st_mode & 0o077 == 0 and Path.cwd().resolve() not in self.path.parents)
        config = json.loads(self.path.read_text())
        ensure(config["team"] == self.team and config["scope"] == "synthetic-originals")
        return config

    def permit(self, sha, context, recheck, *, principal, attempt, work, reserve):
        self.ledger.on_reserve = reserve
        self.ledger.ref = dict(
            team=self.team, member=principal["user"], run=attempt, work=fingerprint(work)
        )
        self.ledger.limits = self.settings.get("limits", {})
        self.ledger.usage = {}
        self.input_hash = fingerprint(context)
        self.ledger.scope = lambda: sha in self._load()["approved"] and recheck()
        # The ledger links each reservation to the original, with no customer text.
        self.provider.batch = sha
        return self.ledger.scope()

    def allowed(self, tool, context):
        return (
            tool == "propose_intake" and fingerprint(context) == self.input_hash and self.ledger.scope()
        )

    def open(self, skill, context):
        return self.provider.open(skill, context)
