#!/usr/bin/env python3
"""Append-only episode capture for the learning loop. No AI calls, no network.

An episode is one automatic record of an evaluated run step: context, signal, pass/fail,
provenance (`CONTEXT.md`). It is raw material only — never itself a rule. This module writes
`memory/episodes.jsonl` (one JSON object per line) and never rewrites or deletes prior lines.

Signals map onto the evaluators that already exist: oracle | watchdog | truth-auditor | human |
tracker (`.planning/LEARNING-LOOP-DEEP-DIVE.md` §2.1).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

VALID_SIGNALS = {"oracle", "watchdog", "truth-auditor", "human", "tracker"}


@dataclass(frozen=True)
class Episode:
    """One evaluated run step. `passed` is the evaluator's verdict (serialized to disk under
    the JSON key `"pass"` per LEARNING-LOOP-DEEP-DIVE.md §2.1 — `pass` is a Python keyword, so
    the attribute is named `passed` internally); `detail` is a short, human-readable reason (the
    provenance a reflector will later read and cite)."""
    stage: str
    signal: str
    passed: bool
    detail: str = ""
    input_ref: str = ""
    run_id: str = ""
    ts: str = field(default_factory=lambda: datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))

    def __post_init__(self) -> None:
        if not self.stage:
            raise ValueError("stage is required")
        if self.signal not in VALID_SIGNALS:
            raise ValueError(f"invalid signal '{self.signal}'. valid: {sorted(VALID_SIGNALS)}")

    def to_dict(self) -> dict:
        """The canonical on-disk shape: {ts, stage, input_ref, signal, pass, detail, run_id}."""
        return {
            "ts": self.ts,
            "stage": self.stage,
            "input_ref": self.input_ref,
            "signal": self.signal,
            "pass": self.passed,
            "detail": self.detail,
            "run_id": self.run_id,
        }


def capture(
    stage: str,
    signal: str,
    passed: bool,
    detail: str = "",
    input_ref: str = "",
    run_id: str = "",
    path: Path | None = None,
) -> Episode:
    """Build an Episode and append it as one JSON line to memory/episodes.jsonl.

    Pure and deterministic apart from the timestamp: same inputs always produce the same
    record shape, and this never reads or judges the existing file — it only appends.
    Creates memory/ and episodes.jsonl if either is missing. Returns the Episode written.
    """
    episode = Episode(
        stage=stage, signal=signal, passed=passed,
        detail=detail, input_ref=input_ref, run_id=run_id,
    )
    target = path if path is not None else ROOT / "memory" / "episodes.jsonl"
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as f:
        f.write(json.dumps(episode.to_dict()) + "\n")
    return episode


def _refresh_performance_notes(root: Path = ROOT) -> None:
    """Best-effort refresh of memory/performance.md after CLI episode logging."""
    try:
        import performance_analytics

        performance_analytics.write_default_report(root)
    except Exception:
        pass


def _main(argv: list[str] | None = None) -> int:
    """Thin CLI: append one episode from arguments. Mirrors status.py's shape."""
    import argparse
    import sys

    parser = argparse.ArgumentParser(
        description="Append one episode to memory/episodes.jsonl (append-only, no AI call).")
    parser.add_argument("--stage", required=True, help="e.g. analyze | positioning | tailor | discovery | render | ops | build | decision")
    parser.add_argument("--signal", required=True, choices=sorted(VALID_SIGNALS))
    parser.add_argument("--pass", dest="passed", action="store_true", help="mark the episode as passed")
    parser.add_argument("--fail", dest="passed", action="store_false", help="mark the episode as failed")
    parser.set_defaults(passed=None)
    parser.add_argument("--detail", default="", help="short human-readable reason")
    parser.add_argument("--input-ref", default="", help="path to the input this episode evaluated")
    parser.add_argument("--run-id", default="", help="identifier correlating episodes from one run")
    args = parser.parse_args(argv)

    if args.passed is None:
        sys.exit("one of --pass or --fail is required")

    episode = capture(
        stage=args.stage, signal=args.signal, passed=args.passed,
        detail=args.detail, input_ref=args.input_ref, run_id=args.run_id,
    )
    _refresh_performance_notes()
    print(json.dumps(episode.to_dict()))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
