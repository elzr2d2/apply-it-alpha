#!/usr/bin/env python3
"""Thin CLI wrapper for the Greenhouse apply driver (ADR-0007 slice S6).

Wiring only — every gate (host allowlist §1, truthfulness validation §2, unmapped-required
fail-closed §3, fresh-approval re-check §4, review-vs-submit split §5, double-apply guard §6,
injectable browser seam §7, hook guard §8) lives in `scripts/apply/driver.py`. This module
resolves inputs (job dir, answers file, profile root, target URL), builds the `AnswersPlan` via
`driver.validate_answers`, and calls `driver.run_apply` — it adds no new gate logic of its own
and never writes a file `run_apply` doesn't already write.

Usage:
    py scripts/apply_greenhouse.py <job-id>                    # fill + screenshot, no submit
    py scripts/apply_greenhouse.py <job-id> --submit           # also submit (needs fresh approval)
    py scripts/apply_greenhouse.py <job-id> --submit --force   # override double-apply guard

On success prints one JSON object to stdout and exits 0. Every refusal — missing job dir,
missing/unreadable answers file, a truthfulness/host/approval failure, or any unmapped required
field — prints a message to stderr and exits 1. A `--submit` run that stops short of an actual
submit (no fresh approval, already submitted, unmapped fields, etc.) is also a refusal (exit 1);
a plain review-mode run that stops at the review gate is the designed human-review flow and is a
success (exit 0).
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from apply import driver

ROOT = Path(__file__).resolve().parent.parent


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Fill (and, behind --submit plus a fresh per-job approval, submit) a Greenhouse "
            "application from a job's human-approved apply_answers.json (ADR-0007)."
        )
    )
    parser.add_argument("job_id", help="Job id, e.g. 2026-07-02__acme-co__ai-engineer")
    parser.add_argument(
        "--submit", action="store_true",
        help="Click final Submit. Requires a fresh per-job APPROVED_FOR_SUBMIT.json marker.",
    )
    parser.add_argument(
        "--force", action="store_true",
        help="Override the double-apply guard (SUBMITTED.json present). Only meaningful with --submit.",
    )
    parser.add_argument(
        "--answers", type=Path, default=None,
        help="Path to apply_answers.json (default: <job-dir>/apply_answers.json)",
    )
    parser.add_argument(
        "--out-dir", type=Path, default=None,
        help="Screenshot output directory (default: the job dir)",
    )
    parser.add_argument(
        "--jobs-root", type=Path, default=None,
        help="Root directory containing job folders (default: jobs/)",
    )
    parser.add_argument(
        "--profile-root", type=Path, default=None,
        help="Profile root for 'profile/...' source resolution (default: profile/)",
    )
    parser.add_argument(
        "--url", default=None,
        help="Target Greenhouse URL (default: read from <job-dir>/meta.json's 'url' key)",
    )
    return parser.parse_args(argv)


def _resolve_url(args: argparse.Namespace, job_dir: Path) -> str | None:
    """Return the target URL, or None if it cannot be resolved (caller refuses)."""
    if args.url:
        return args.url

    meta_path = job_dir / "meta.json"
    if not meta_path.exists():
        print(f"Refusing: no --url given and {meta_path} not found", file=sys.stderr)
        return None
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Refusing: could not read/parse {meta_path}: {exc}", file=sys.stderr)
        return None

    url = meta.get("url", "")
    if not url:
        print(f"Refusing: no --url given and {meta_path} has no 'url'", file=sys.stderr)
        return None
    return url


def main(argv: list[str] | None = None, *, browser: driver.Browser | None = None) -> int:
    """CLI entry point. `browser` is a test-only injection seam — production callers (the
    `__main__` block) always leave it `None`, letting `driver.run_apply` build the real browser."""
    args = _parse_args(argv)

    jobs_root = args.jobs_root if args.jobs_root is not None else ROOT / "jobs"
    profile_root = args.profile_root if args.profile_root is not None else ROOT / "profile"

    job_dir = jobs_root / args.job_id
    if not job_dir.is_dir():
        print(f"Refusing: job dir not found: {job_dir}", file=sys.stderr)
        return 1

    answers_path = args.answers if args.answers is not None else job_dir / "apply_answers.json"
    if not answers_path.exists():
        print(f"Refusing: answers file not found: {answers_path}", file=sys.stderr)
        return 1
    try:
        answers = json.loads(answers_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Refusing: could not read/parse answers file {answers_path}: {exc}", file=sys.stderr)
        return 1

    url = _resolve_url(args, job_dir)
    if url is None:
        return 1

    out_dir = args.out_dir if args.out_dir is not None else job_dir

    try:
        plan = driver.validate_answers(answers, job_dir, profile_root=profile_root)
    except driver.AnswersError as exc:
        print(f"Refusing: {exc}", file=sys.stderr)
        return 1

    try:
        result = driver.run_apply(
            url,
            plan,
            submit=args.submit,
            force=args.force,
            screenshot_dir=out_dir,
            browser=browser,
            job_dir=job_dir,
            now=datetime.now(timezone.utc),
        )
    except (driver.HostError, driver.PlaywrightUnavailable, ValueError) as exc:
        print(f"Refusing: {exc}", file=sys.stderr)
        return 1

    if result.unmapped:
        print(f"Refusing: {result.stopped_reason}", file=sys.stderr)
        return 1

    if args.submit and not result.submitted:
        print(f"Refusing: {result.stopped_reason}", file=sys.stderr)
        return 1

    payload = {
        "job_id": args.job_id,
        "url": url,
        "filled": result.filled,
        "submitted": result.submitted,
        "screenshot": str(result.screenshot) if result.screenshot else None,
        "unmapped": result.unmapped,
        "stopped_reason": result.stopped_reason,
    }
    print(json.dumps(payload))
    return 0


if __name__ == "__main__":
    sys.exit(main())
