"""Fixture-table parity test: the same marker shapes, fed through the hook's
load_active_approvals, must produce the intended active/inactive verdict — and the two TTL
sources (approve_submit's write-time constant vs. the hook's documentation constant) must not
silently diverge (ADR-0007 §4).
"""
import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import approve_submit

_spec = importlib.util.spec_from_file_location(
    "no_autosubmit", Path(__file__).resolve().parent.parent / ".claude" / "hooks" / "no_autosubmit.py")
no_autosubmit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(no_autosubmit)

JOB_ID = "2026-07-02__acme__qa-engineer"
JOB_URL = "https://boards.greenhouse.io/acme/jobs/123"


def _write_marker(tmp_path, doc, job_id=JOB_ID):
    job_dir = tmp_path / "jobs" / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    (job_dir / "APPROVED_FOR_SUBMIT.json").write_text(json.dumps(doc), encoding="utf-8")


def _base(now):
    return {"job_id": JOB_ID, "url": JOB_URL, "approved_at": now.isoformat(), "approved_by": "human"}


def test_ttl_constants_stay_in_parity():
    """The two TTL constants (write-time policy vs. hook's message-only mirror) must match."""
    assert approve_submit.APPROVAL_TTL_HOURS == no_autosubmit.APPROVAL_TTL_HOURS


def _make_fixture_table():
    now = datetime.now(timezone.utc)
    return [
        ("fresh", {**_base(now), "expires_at": (now + timedelta(hours=24)).isoformat()}, True),
        ("exactly_at_expiry", {**_base(now), "expires_at": now.isoformat()}, False),
        ("expiry_plus_1s_past",
         {**_base(now), "expires_at": (now - timedelta(seconds=1)).isoformat()}, False),
        ("missing_expires_at", {**_base(now)}, False),
        ("naive_tz_future",
         {**_base(now),
          "expires_at": (now + timedelta(hours=1)).replace(tzinfo=None).isoformat()}, True),
    ]


def test_fixture_table_verdicts_match_intent(tmp_path):
    for label, doc, expect_active in _make_fixture_table():
        job_id = f"{JOB_ID}__{label}"
        doc = {**doc, "job_id": job_id}
        _write_marker(tmp_path, doc, job_id=job_id)

    approvals = no_autosubmit.load_active_approvals(tmp_path)
    active_job_ids = {a["job_id"] for a in approvals}

    for label, _doc, expect_active in _make_fixture_table():
        job_id = f"{JOB_ID}__{label}"
        is_active = job_id in active_job_ids
        assert is_active == expect_active, f"{label}: expected active={expect_active}, got {is_active}"
