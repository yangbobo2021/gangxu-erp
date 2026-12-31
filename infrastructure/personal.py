# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Explicitly provisioned synthetic office. No credentials or model decisions in the browser."""

from pathlib import Path
import json

from .mail_agent import BatchLedger
from .standard import Standard, ensure, fingerprint


class PersonalTransport:
    def __init__(self, path, team):
        self.team = team
        self.path = Path(path).resolve(strict=True)
        self.config = self._load()
        self.ledger = BatchLedger(self.config["ledger"])
        self.provider = Standard(self.config["key_file"], self.ledger, self.allowed, "")
        self.bound = None

    def _load(self):
        ensure(self.path.stat().st_mode & 0o077 == 0 and Path.cwd().resolve() not in self.path.parents)
        cfg = json.loads(self.path.read_text())
        ensure(cfg.get("team") == self.team and cfg.get("scope") == "synthetic-work")
        return cfg

    def authorize(self, job, skill, data, recheck, reserve):
        self.ledger.usage = {}
        self.bound = None
        cfg = self._load()
        ensure(cfg == self.config and job.team_id == self.team and job.role in cfg["roles"])
        expected = {"plan": "organize_inquiry", "work": "review_work", "extract": "extract_source"}
        if job.intent == "prepare":
            expected["prepare"] = "prepare_result" if job.scope["step"] else "prepare_task"
        ensure(skill.tool == expected.get(job.intent))
        if job.intent == "extract":
            ensure(job.scope["source"] in cfg["approved"])
        else:
            ensure(
                cfg.get("synthetic_questions") is True
                or fingerprint(job.request["question"]) in cfg.get("questions", [])
            )
        self.provider.batch = str(job.pk)
        self.bound = fingerprint(data)
        self.ledger.on_reserve = reserve
        self.ledger.scope = lambda: self._load() == cfg and recheck()
        self.ledger.tool = skill.tool
        self.ledger.limits = cfg.get("limits", {})
        self.ledger.ref = dict(
            team=self.team,
            member=job.actor_id,
            run=str(job.pk),
            work=fingerprint([self.team, str(job.inquiry), job.scope.get("targets")]),
        )
        if job.intent == "prepare":
            self.ledger.ref["work"] = job.scope["round"]
            self.ledger.limits = {
                **self.ledger.limits,
                "work": min(2, self.ledger.limits.get("work", 2)),
            }
        ensure(self.ledger.scope())

    def allowed(self, tool, data):
        return self.bound == fingerprint(data) and tool == self.ledger.tool and self.ledger.scope()

    def open(self, skill, context):
        return self.provider.open(skill, context)
