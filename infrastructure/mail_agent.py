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

    def reserve(self, request_hash, size, tool, batch):
        ensure(self.scope and self.scope() and tool == "propose_intake")
        number = super().reserve(request_hash, size, tool, batch)
        self.usage.update(request=number, billed="unknown")
        return number

    def append(self, data):
        super().append(data)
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

    def permit(self, sha, context, recheck):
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
