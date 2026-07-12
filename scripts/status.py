#!/usr/bin/env python3
"""Change a job's status and log it to history. No AI calls."""
import json, sys
from datetime import date
from pathlib import Path

from atomic_io import atomic_write_text, job_lock

ROOT = Path(__file__).resolve().parent.parent
VALID = {"found","to_apply","applied","waiting","hr_contacted","interview",
         "offer","rejected","follow_up_needed","skipped"}

def update_status(job_id: str, new: str, next_action: str = "", next_date: str | None = None) -> dict:
    """Set job_id's status, log it to history in both meta.json and the tracker, and return the
    updated meta dict.

    Callable core shared by main() (CLI) and scripts/server.py's POST /api/status. Raises
    ValueError for an invalid status, FileNotFoundError if the job folder doesn't exist — callers
    (CLI or server) decide how to surface those.
    """
    if new not in VALID:
        raise ValueError(f"invalid status '{new}'. valid: {sorted(VALID)}")

    meta_path = ROOT / "jobs" / job_id / "meta.json"
    if not meta_path.exists():
        raise FileNotFoundError(f"no job folder for id {job_id}")

    with job_lock(job_id):
        today = date.today().isoformat()
        meta = json.loads(meta_path.read_text())
        meta["status"] = new
        meta.setdefault("status_history", []).append({"status": new, "date": today})
        if next_action: meta["next_action"] = next_action
        if next_date: meta["next_action_date"] = next_date
        atomic_write_text(meta_path, json.dumps(meta, indent=2))

        p = ROOT / "data" / "jobs.json"
        jobs = json.loads(p.read_text()) if p.exists() else []
        for j in jobs:
            if j.get("id") == job_id:
                j.update({"status": new})
                j.setdefault("status_history", []).append({"status": new, "date": today})
                if next_action: j["next_action"] = next_action
                if next_date: j["next_action_date"] = next_date
        atomic_write_text(p, json.dumps(jobs, indent=2))
    return meta

def main():
    if len(sys.argv) < 3:
        sys.exit("usage: status.py <job-id> <new-status> [--next 'text' --date YYYY-MM-DD]")
    job_id, new = sys.argv[1], sys.argv[2]
    next_action, next_date = "", None
    if "--next" in sys.argv:
        next_action = sys.argv[sys.argv.index("--next") + 1]
    if "--date" in sys.argv:
        next_date = sys.argv[sys.argv.index("--date") + 1]

    try:
        update_status(job_id, new, next_action, next_date)
    except (ValueError, FileNotFoundError) as exc:
        sys.exit(str(exc))
    print(f"{job_id} -> {new}")

if __name__ == "__main__":
    main()
