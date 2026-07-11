"""Test-owned helpers for seeding fixture state (NOT code under test)."""
import json
from pathlib import Path


def write_tracker(root: Path, jobs: list) -> Path:
    p = root / "data" / "jobs.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(jobs, indent=2))
    return p


def write_meta(root: Path, job_id: str, meta: dict) -> Path:
    d = root / "jobs" / job_id
    d.mkdir(parents=True, exist_ok=True)
    p = d / "meta.json"
    p.write_text(json.dumps(meta, indent=2))
    return p


def read_json(path: Path):
    return json.loads(Path(path).read_text())
