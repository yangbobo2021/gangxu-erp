# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Explicitly opt-in standard API transport for the authorized synthetic acceptance batch."""

import fcntl
import hashlib
import json
import os
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from core.agent import Unavailable

MODEL = "glm-5.3-flash"
BASE = "https://open.bigmodel.cn/api/paas/v4/"
LIMIT = 3000


def fingerprint(value):
    if isinstance(value, bytes):
        raw = value
    else:
        raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def ensure(value):
    if not value:
        raise Unavailable("外部调用被范围或预算检查阻止。")


def tool_fields(schema):
    """The SDK may expand references. Top-level inputs and fixed values cannot change."""
    ensure(isinstance(schema, dict) and schema.get("type") == "object")
    properties = schema.get("properties")
    required = schema.get("required", [])
    ensure(isinstance(properties, dict) and isinstance(required, list))
    ensure(all(isinstance(name, str) and name in properties for name in required))
    ensure(all(isinstance(field, dict) for field in properties.values()))
    contract = {"properties": sorted(properties), "required": sorted(required)}
    fixed = {name: field["const"] for name, field in properties.items() if "const" in field}
    if fixed:
        contract["constants"] = fixed
    return contract


class Ledger:
    """Append and fsync a reservation before every network attempt, including failures."""

    def __init__(self, path):
        self.usage = {}
        self.path = Path(path).resolve()
        ensure(self.path.is_file() and self.path.stat().st_mode & 0o077 == 0)
        ensure(Path.cwd().resolve() not in self.path.parents)

    def append(self, data):
        with self.path.open("r+", encoding="utf8") as output:
            fcntl.flock(output, fcntl.LOCK_EX)
            entries = [json.loads(line) for line in output]
            ensure(
                entries
                and entries[0] == {"authorized": "synthetic-only", "max_calls": 10, "max_fen": 1000}
            )
            if data["type"] == "reserve":
                prior = [entry for entry in entries[1:] if entry["type"] == "reserve"]
                ensure(len(prior) < 10 and sum(e["hold_fen"] for e in prior) + data["hold_fen"] <= 1000)
                # Scoped sending paths additionally cap work per person, tool and run
                # within the same locked ledger as the enterprise budget.
                if "run" in data:
                    limits = self.limits
                    for key in ("team", "member", "tool", "work", "run"):
                        cap = 1 if key == "run" else limits.get(key, 10)
                        ensure(type(cap) is int and 0 < cap <= 10)
                        ensure(sum(e.get(key) == data[key] for e in prior) < cap)
            output.seek(0, 2)
            output.write(json.dumps(data, sort_keys=True) + "\n")
            output.flush()
            os.fsync(output.fileno())
        if data["type"] == "response" and data["request"] == self.usage.get("request"):
            self.usage = {key: value for key, value in data.items() if key != "type"}
            self.usage["billed"] = "reported" if data.get("tokens") else "unknown"

    def reserve(self, request_hash, size, tool, batch):
        # 90 fen covers 30k billed tokens at the conservative test allowance of 30 yuan per million.
        ensure(0 < size <= 21000)
        entry = {
            "type": "reserve",
            "request": uuid4().hex,
            "tool": tool,
            "bytes": size,
            "hold_fen": 90,
            "body_sha256": request_hash,
            "created": time.time(),
            "batch": batch,
        }
        self.append(entry)
        self.usage = {"request": entry["request"], "billed": "unknown"}
        return entry["request"]

    def timed_out(self, number, phase, seconds):
        if number and self.usage.get("request") == number and "http" not in self.usage:
            self.usage["timeout"] = {"phase": phase, "seconds": seconds}


class Standard:
    def __init__(self, key_file, ledger, permit, batch):
        self.key_file = Path(key_file).resolve()
        self.ledger = ledger
        self.permit = permit
        self.batch = batch

    @contextmanager
    def open(self, skill, context):
        import httpx
        from langchain_openai import ChatOpenAI

        ensure(self.permit(skill.tool, context))
        ensure(self.key_file.is_file() and self.key_file.stat().st_mode & 0o077 == 0)
        ensure(Path.cwd().resolve() not in self.key_file.parents)
        api_key = self.key_file.read_text().strip()
        ensure(api_key and "\n" not in api_key)
        stats = {}
        reservation = None

        def before(request):
            nonlocal reservation
            body = json.loads(request.content)
            ensure(reservation is None and str(request.url) == BASE + "chat/completions")
            ensure(request.method == "POST" and body.get("model") == MODEL and not body.get("stream"))
            ensure(0 < body.get("max_completion_tokens", body.get("max_tokens", 100000)) <= LIMIT)
            ensure([t["function"]["name"] for t in body.get("tools", [])] == [skill.tool])
            actual = tool_fields(body["tools"][0]["function"].get("parameters"))
            if actual != tool_fields(skill.schema.model_json_schema()):
                raise Unavailable("模型请求中的工具字段与当前授权不符，已在发送前停止。")
            stats["tool_fields_sha256"] = fingerprint(actual)
            messages = body["messages"]
            ensure(
                len(messages) == 2 and messages[0]["role"] == "system" and messages[1]["role"] == "user"
            )
            ensure(
                messages[0]["content"] == skill.instructions
                and json.loads(messages[1]["content"]) == context
            )
            reservation = self.ledger.reserve(
                fingerprint(request.content), len(request.content), skill.tool, self.batch
            )

        def after(response):
            response.read()
            stats.update(
                request=reservation, http=response.status_code, model=MODEL, returned=time.time()
            )
            if response.status_code == 200:
                data = response.json()
                usage = data.get("usage", {})
                stats.update(
                    response_sha256=fingerprint(response.content),
                    receipt_sha256=fingerprint(data.get("id")),
                    model=data.get("model"),
                    input=usage.get("prompt_tokens"),
                    output=usage.get("completion_tokens"),
                    tokens=usage.get("total_tokens"),
                    finish=data["choices"][0].get("finish_reason"),
                )
            self.ledger.append({"type": "response", **stats})
            ensure(stats["http"] == 200 and stats["model"] == MODEL and stats["finish"] != "length")
            ensure(0 < stats["tokens"] <= 30000)

        # A slow proposal can outlast a minute. Keep connection setup short and
        # leave room for the three-minute worker recovery check. No second attempt.
        # Both SDK clients accept the tuple (connect, read, write, pool).
        timeout = (10.0, 100.0, 10.0, 10.0)
        stages = {
            httpx.ConnectTimeout: "connect",
            httpx.ReadTimeout: "read",
            httpx.WriteTimeout: "write",
            httpx.PoolTimeout: "pool",
        }
        ledger = self.ledger

        class MeteredClient(httpx.Client):
            def send(self, request, **kwargs):
                try:
                    return super().send(request, **kwargs)
                except httpx.TimeoutException as exc:
                    # Capture only the stage before SDKs wrap the original exception.
                    phase = stages.get(type(exc))
                    if phase:
                        ledger.timed_out(reservation, phase, request.extensions["timeout"][phase])
                    raise

        with MeteredClient(
            timeout=timeout,
            follow_redirects=False,
            trust_env=False,
            event_hooks={"request": [before], "response": [after]},
        ) as client:
            model = ChatOpenAI(
                model=MODEL,
                base_url=BASE,
                api_key=api_key,
                temperature=0.1,
                max_tokens=LIMIT,
                http_client=client,
                http_socket_options=(),
                max_retries=0,
                timeout=timeout,
                use_responses_api=False,
            )
            yield model, stats
