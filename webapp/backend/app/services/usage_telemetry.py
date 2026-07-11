"""API-usage telemetry (S3): append one compact JSON event per LIVE Anthropic API call.

Every LIVE call from `services.ai.complete` self-records at its own call site through this
module's `record()`. This module NEVER raises to its caller -- a telemetry failure (bad path,
disk full, ...) must never break a generation or audit call. It writes ONLY to
`config.usage_log_path()` (or an explicit `path=` override, used by tests) -- never
`memory/episodes.jsonl`, which is a separate, unrelated learning-loop log.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .. import config


def record(stage: str, metrics: dict, *, passed: bool | None = None, path: Path | None = None) -> None:
    """Append one JSON line describing one live Anthropic API call.

    `stage` is caller-supplied ("cv", "cover_letter", "truth_audit", ...). `metrics` carries
    model/token/latency/stop_reason fields collected by `ai.complete`'s `usage_sink`. `passed` is
    set ONLY by the truth-audit caller (PASS/FAIL as a bool); generation callers pass `None` and
    the "pass" key is omitted entirely. Never raises -- any exception is swallowed and this
    simply returns without writing.
    """
    try:
        event = {
            "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "stage": stage,
            "model": metrics.get("model"),
            "input_tokens": metrics.get("input_tokens"),
            "output_tokens": metrics.get("output_tokens"),
            "latency_ms": metrics.get("latency_ms"),
            "stop_reason": metrics.get("stop_reason"),
        }
        if metrics.get("cache_creation_tokens") is not None:
            event["cache_creation_tokens"] = metrics["cache_creation_tokens"]
        if metrics.get("cache_read_tokens") is not None:
            event["cache_read_tokens"] = metrics["cache_read_tokens"]
        if passed is not None:
            event["pass"] = passed

        target = path if path is not None else config.usage_log_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event) + "\n")
    except Exception:
        return
