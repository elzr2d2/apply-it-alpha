#!/usr/bin/env python3
"""Populate `jobs/<id>/jd.txt` from a headless-render liveness check (ADR-0005 slice 4).

Reuses `sources.liveness.verify_lead` for ALL host/denylist/cap gating — no verdict or
allowlist logic lives here. Only a `LIVE` verdict is ever written, and by default an existing
non-empty `jd.txt` is left untouched (the empty-until-human-paste contract `scripts/add_job.py`
establishes is not overwritten without `--overwrite`).

The text written is `LivenessResult.text` — the rendered page body ADR-0005's headless render
extracts. That body may include nav/footer boilerplate and is a JD *input* to be cleaned up by a
human or `analyze-job`, not truth-audited application material itself.

Usage:
    py scripts/fetch_jd.py <job-id> [--url URL] [--overwrite] [--db path/to/sources.db]

Exits 0 in the normal case (writing or declining to write are both reported outcomes, not
errors) with `{"verdict", "reason", "url", "wrote", "write_reason", "jd_path"}` JSON on stdout.
Exits 1 (stderr message, no JSON) if the job id is unknown (no `meta.json`) or no URL can be
resolved.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from atomic_io import atomic_write_text  # noqa: E402
from sources import config, liveness, store  # noqa: E402
from sources.liveness import LivenessResult  # noqa: E402

DEFAULT_DB_PATH = ROOT / "data" / "sources.db"


def decide_write(jd_path: Path, result: LivenessResult, *, overwrite: bool) -> tuple[bool, str]:
    """Pure policy decision: should the rendered `result.text` be written to `jd_path`?

    Read-only — no write side effects here. Returns `(should_write, reason)`:
    - a non-LIVE verdict never writes;
    - an existing `jd_path` with non-empty content is left alone unless `overwrite` is True
      (protects human-pasted JD text — the `add_job.py` empty-`jd.txt` contract);
    - otherwise writes.
    """
    if result.verdict != "LIVE":
        return False, f"verdict {result.verdict}; not writing"

    has_content = jd_path.exists() and jd_path.read_text(encoding="utf-8").strip() != ""
    if has_content and not overwrite:
        return False, "jd.txt already has content; use --overwrite"

    return True, "writing extracted JD text"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Fetch and write a job's JD text from a headless-render liveness check "
        "(ADR-0005), for allowlisted ATS hosts only, LIVE verdicts only."
    )
    parser.add_argument("job_id", help="job id, e.g. 2026-07-02__acme-co__ai-engineer")
    parser.add_argument("--url", default=None, help="lead URL; defaults to jobs/<job_id>/meta.json's url")
    parser.add_argument(
        "--overwrite", action="store_true", help="overwrite existing non-empty jd.txt content"
    )
    parser.add_argument(
        "--db",
        default=str(DEFAULT_DB_PATH),
        help="path to the sources sqlite db (default: data/sources.db under the repo root)",
    )
    args = parser.parse_args(argv)

    job_dir = ROOT / "jobs" / args.job_id
    meta_path = job_dir / "meta.json"
    if not meta_path.exists():
        print(f"Refusing: {meta_path} not found — unknown job id.", file=sys.stderr)
        return 1

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    url = args.url if args.url is not None else meta.get("url", "")
    if not url:
        print(f"Refusing: no URL given and {meta_path} has no url.", file=sys.stderr)
        return 1

    conn = store.connect(args.db)
    store.migrate(conn)

    env_path = ROOT / ".env"
    allowlist = config.ats_render_allowlist(env_path)
    cap = config.render_daily_cap(env_path)

    result = liveness.verify_lead(url, conn=conn, allowlist=allowlist, cap=cap)

    jd_path = job_dir / "jd.txt"
    should_write, write_reason = decide_write(jd_path, result, overwrite=args.overwrite)
    if should_write:
        atomic_write_text(jd_path, result.text)

    payload = {
        "verdict": result.verdict,
        "reason": result.reason,
        "url": result.url,
        "wrote": should_write,
        "write_reason": write_reason,
        "jd_path": str(jd_path),
    }
    print(json.dumps(payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
