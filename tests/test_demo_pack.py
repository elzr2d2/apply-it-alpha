"""Demo data pack (Alex Doe) — slice 4, .planning/SLICE4-DEMO-DATA-PLAN.md.

The demo pack lives entirely under demo/ (profile, tracker, one full jobs/<id>/ artifact set) and
must never collide with real private data. These tests only ever read demo/ and, for the render
proof, write into the sandbox tmp ROOT (never the real repo). Mirrors the sandbox fixture
(conftest.py) and payload-extraction pattern (test_dashboard.py) used by the rest of the suite.
"""
import json
import re
import shutil
from pathlib import Path

import model
import build_dashboard

REPO = Path(__file__).resolve().parent.parent
DEMO = REPO / "demo"

CLOSED_STATUSES = {"rejected", "skipped", "follow_up_needed"}
FULL_SET_ID = "2026-07-02__globex__applied-ai-engineer"

# Option A (locked, .planning/SLICE4-DEMO-DATA-PLAN.md §4): Offer shown, Applied column empty.
EXPECTED_STATUSES = {
    "2026-07-06__northwind__ai-engineer": "found",
    FULL_SET_ID: "to_apply",
    "2026-06-24__umbrella__ai-automation-engineer": "waiting",
    "2026-06-18__contoso__senior-ai-engineer": "interview",
    "2026-06-12__initech__genai-platform-engineer": "offer",
    "2026-06-15__wonka__ml-research-engineer": "skipped",
}


def _load_demo_jobs():
    return json.loads((DEMO / "data" / "jobs.json").read_text(encoding="utf-8"))


def test_demo_tracker_validates_against_model():
    jobs = _load_demo_jobs()
    assert len(jobs) == 6
    for job in jobs:
        validated = model.Job(**job)
        assert validated.status in model.STATUSES


def test_demo_jobs_cover_columns_and_closed_rail():
    jobs = _load_demo_jobs()
    by_id = {j["id"]: j["status"] for j in jobs}
    assert by_id == EXPECTED_STATUSES

    statuses = set(by_id.values())
    assert statuses & CLOSED_STATUSES, "expected at least one job in the Closed rail"
    assert "offer" in statuses, "Option A locks in a visible Offer job"
    assert "applied" not in statuses, "Option A locks the Applied column empty"
    # pipeline columns (Found / To Apply / In Process / Interview / Offer) all populated
    assert {"found", "to_apply", "waiting", "interview", "offer"} <= statuses


def test_every_demo_artifact_is_sample_marked():
    jobs = _load_demo_jobs()
    for job in jobs:
        assert job.get("source") == "demo"
        assert job.get("notes", "").startswith("SAMPLE DATA")

    for text_path in [
        DEMO / "profile" / "cv_master.example.md",
        DEMO / "profile" / "preferences.example.yaml",
    ]:
        assert "SAMPLE DATA" in text_path.read_text(encoding="utf-8")

    full_set_dir = DEMO / "jobs" / FULL_SET_ID
    for name in ["jd.txt", "analysis.md", "cv_tailored.md", "cover_letter.md"]:
        assert "SAMPLE DATA" in (full_set_dir / name).read_text(encoding="utf-8")

    meta = json.loads((full_set_dir / "meta.json").read_text(encoding="utf-8"))
    assert meta["source"] == "demo"
    assert meta["notes"].startswith("SAMPLE DATA")


def test_full_set_meta_marks_truth_audit_pass():
    meta = json.loads((DEMO / "jobs" / FULL_SET_ID / "meta.json").read_text(encoding="utf-8"))
    assert meta["truth_audit"] == "PASS"
    assert meta["source"] == "demo"


def _stage_demo_pack(root: Path):
    """Copy the demo pack into root at CANONICAL paths (profile/, data/, jobs/<id>/) — the same
    layout build_dashboard.main() reads in the real repo, isolated to the sandbox tmp ROOT."""
    profile_dir = root / "profile"
    profile_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy(DEMO / "profile" / "cv_master.example.md", profile_dir / "cv_master.md")
    shutil.copy(DEMO / "profile" / "preferences.example.yaml", profile_dir / "preferences.yaml")

    data_dir = root / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy(DEMO / "data" / "jobs.json", data_dir / "jobs.json")

    demo_job_dir = DEMO / "jobs" / FULL_SET_ID
    job_dir = root / "jobs" / FULL_SET_ID
    shutil.copytree(demo_job_dir, job_dir)


def test_demo_pack_renders_full_board(sandbox):
    _stage_demo_pack(sandbox)

    build_dashboard.main()
    html = (sandbox / "dashboard" / "index.html").read_text(encoding="utf-8")
    payload = json.loads(re.search(r"const D = (\{.*\});", html).group(1))

    assert len(payload["jobs"]) == 6
    payload_ids = {j["id"] for j in payload["jobs"]}
    assert payload_ids == set(EXPECTED_STATUSES)
    # the written file is always the redacted payload — profile content must not be embedded
    assert payload["cv_master"] is None
    assert "Alex Doe" not in html

    private = build_dashboard.build_payload(include_private=True)
    assert "Alex Doe" in private["cv_master"]

    previews = private["previews"][FULL_SET_ID]
    assert previews["analysis"] is not None
    assert previews["cv_tailored"] is not None
    assert previews["cover_letter"] is not None
