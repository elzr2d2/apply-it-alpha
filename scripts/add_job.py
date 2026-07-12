#!/usr/bin/env python3
"""Scaffold a new job folder + meta.json + tracker entry. No AI calls."""
import argparse, json, re
from datetime import date
from pathlib import Path

from atomic_io import atomic_write_text, job_lock

ROOT = Path(__file__).resolve().parent.parent

def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")

def upsert_tracker(meta: dict):
    p = ROOT / "data" / "jobs.json"
    jobs = json.loads(p.read_text()) if p.exists() and p.read_text().strip() else []
    jobs = [j for j in jobs if j.get("id") != meta["id"]] + [meta]
    atomic_write_text(p, json.dumps(jobs, indent=2))

def create_job(company: str, role: str, url: str = "", source: str = "") -> dict:
    """Scaffold jobs/<id>/ (jd.txt + meta.json), upsert the tracker, and return the meta dict.

    Callable core shared by main() (CLI) and scripts/server.py's POST /api/triage — both must
    land a job the same way, so this is the single place that owns id/folder/meta shape.
    """
    today = date.today().isoformat()
    job_id = f"{today}__{slug(company)}__{slug(role)}"
    folder = ROOT / "jobs" / job_id
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "jd.txt").touch()

    meta = {
        "id": job_id, "company": company, "role": role,
        "source": source, "url": url, "date_found": today,
        "match_score": None, "decision": None, "status": "found",
        "status_history": [{"status": "found", "date": today}],
        "next_action": "", "next_action_date": None, "notes": "", "files": {},
    }
    with job_lock(job_id):
        atomic_write_text(folder / "meta.json", json.dumps(meta, indent=2))
        upsert_tracker(meta)
    return meta

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--company", required=True)
    ap.add_argument("--role", required=True)
    ap.add_argument("--url", default="")
    ap.add_argument("--source", default="")
    a = ap.parse_args()

    meta = create_job(a.company, a.role, a.url, a.source)
    print(f"Created jobs/{meta['id']}")
    print(f"Paste the job description into jobs/{meta['id']}/jd.txt")

if __name__ == "__main__":
    main()
