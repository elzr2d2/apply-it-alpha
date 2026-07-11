#!/usr/bin/env python3
"""Record per-job human approval for automated submission.

Writes jobs/<job-id>/APPROVED_FOR_SUBMIT.json, the marker no_autosubmit.py checks before letting
a submit-shaped command through. Run this ONLY after the human has reviewed the job's final
tailored output (CV, cover letter, every form answer) and explicitly confirmed submission in this
session — the --confirmed flag is that attestation, not a formality.

Usage:
    py scripts/approve_submit.py <job-id> --confirmed [--note "..."]
    py scripts/approve_submit.py <job-id> --revoke

The marker stamps its own expires_at (approved_at + APPROVAL_TTL_HOURS) at write time; readers
(no_autosubmit.py hook, the driver) only compare now < expires_at, never recompute a TTL. A
marker never applies to another job. Revoke deletes it.
"""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APPROVAL_FILENAME = "APPROVED_FOR_SUBMIT.json"
# Single policy source for the approval window: this write site stamps expires_at from it.
# Readers (no_autosubmit.py hook, the driver) must only compare now < expires_at — never
# recompute a TTL themselves.
APPROVAL_TTL_HOURS = 24


def main() -> int:
    parser = argparse.ArgumentParser(description="Record human approval for automated submission of one job.")
    parser.add_argument("job_id", help="Job id, e.g. 2026-07-02__acme-co__ai-engineer")
    parser.add_argument("--confirmed", action="store_true",
                        help="Attest that the human reviewed the final output and approved submission.")
    parser.add_argument("--revoke", action="store_true", help="Delete this job's approval marker.")
    parser.add_argument("--note", default="", help="Optional context, e.g. what was reviewed.")
    args = parser.parse_args()

    job_dir = ROOT / "jobs" / args.job_id
    meta_path = job_dir / "meta.json"
    marker_path = job_dir / APPROVAL_FILENAME

    if args.revoke:
        if marker_path.exists():
            marker_path.unlink()
            print(f"Revoked: {marker_path}")
        else:
            print("No approval marker to revoke.")
        return 0

    if not args.confirmed:
        print("Refusing: pass --confirmed only after the human explicitly reviewed and approved "
              "this job's final output (CV, cover letter, every form answer) in-session.",
              file=sys.stderr)
        return 1

    if not meta_path.exists():
        print(f"Refusing: {meta_path} not found — unknown job id.", file=sys.stderr)
        return 1

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(hours=APPROVAL_TTL_HOURS)
    marker = {
        "job_id": args.job_id,
        "url": meta.get("url", ""),
        "approved_at": now.isoformat(),
        "expires_at": expires_at.isoformat(),
        "approved_by": "human",
        "note": args.note,
    }
    marker_path.write_text(json.dumps(marker, indent=2) + "\n", encoding="utf-8")
    print(f"Approved for submit (expires {expires_at.isoformat()}): {marker_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
