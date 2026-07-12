#!/usr/bin/env python3
"""Mirror a job's positioning fields from meta.json into the tracker. No AI calls."""
import json, sys
from pathlib import Path

from atomic_io import atomic_write_text

ROOT = Path(__file__).resolve().parent.parent
FIELDS = ("positioning_mode", "positioning_confidence", "positioning_runner_up", "positioning_why")

def main():
    if len(sys.argv) < 3 or sys.argv[1] != "--id":
        sys.exit("usage: sync_positioning.py --id <job-id>")
    job_id = sys.argv[2]

    meta_path = ROOT / "jobs" / job_id / "meta.json"
    if not meta_path.exists():
        sys.exit(f"no job folder for id {job_id}")
    meta = json.loads(meta_path.read_text())

    p = ROOT / "data" / "jobs.json"
    jobs = json.loads(p.read_text()) if p.exists() else []
    match = next((j for j in jobs if j.get("id") == job_id), None)
    if match is None:
        sys.exit(f"no tracker record for id {job_id}")

    for field in FIELDS:
        if field in meta:
            match[field] = meta[field]
    atomic_write_text(p, json.dumps(jobs, indent=2))
    print(f"{job_id} -> positioning synced")

if __name__ == "__main__":
    main()
