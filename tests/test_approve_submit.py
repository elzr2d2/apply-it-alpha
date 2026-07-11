"""approve_submit.py — writing the per-job APPROVED_FOR_SUBMIT.json marker.

Covers the ADR-0007 self-describing-expiry contract: the marker must carry a parseable
expires_at == approved_at + APPROVAL_TTL_HOURS, both ISO-utc, so downstream readers (the
no_autosubmit.py hook, the driver) never need to recompute a TTL themselves.
"""
import json
from datetime import datetime, timedelta, timezone

import approve_submit


def _write_meta(tmp_path, job_id, url="https://boards.greenhouse.io/acme/jobs/123"):
    job_dir = tmp_path / "jobs" / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    (job_dir / "meta.json").write_text(json.dumps({"url": url}), encoding="utf-8")
    return job_dir


def test_confirmed_approval_writes_expires_at_24h_after_approved_at(monkeypatch, tmp_path):
    monkeypatch.setattr(approve_submit, "ROOT", tmp_path)
    job_id = "2026-07-02__acme__qa-engineer"
    _write_meta(tmp_path, job_id)

    import sys
    monkeypatch.setattr(sys, "argv", ["approve_submit.py", job_id, "--confirmed"])
    rc = approve_submit.main()
    assert rc == 0

    marker_path = tmp_path / "jobs" / job_id / "APPROVED_FOR_SUBMIT.json"
    doc = json.loads(marker_path.read_text(encoding="utf-8"))

    approved_at = datetime.fromisoformat(doc["approved_at"])
    expires_at = datetime.fromisoformat(doc["expires_at"])
    assert approved_at.tzinfo is not None
    assert expires_at.tzinfo is not None
    assert expires_at - approved_at == timedelta(hours=approve_submit.APPROVAL_TTL_HOURS)
    # sanity: written expiry is in the future relative to now
    assert expires_at > datetime.now(timezone.utc)


def test_revoke_removes_marker(monkeypatch, tmp_path):
    monkeypatch.setattr(approve_submit, "ROOT", tmp_path)
    job_id = "2026-07-02__acme__qa-engineer"
    job_dir = _write_meta(tmp_path, job_id)
    marker_path = job_dir / "APPROVED_FOR_SUBMIT.json"
    marker_path.write_text("{}", encoding="utf-8")

    import sys
    monkeypatch.setattr(sys, "argv", ["approve_submit.py", job_id, "--revoke"])
    rc = approve_submit.main()
    assert rc == 0
    assert not marker_path.exists()


def test_unconfirmed_refuses_to_write(monkeypatch, tmp_path):
    monkeypatch.setattr(approve_submit, "ROOT", tmp_path)
    job_id = "2026-07-02__acme__qa-engineer"
    _write_meta(tmp_path, job_id)

    import sys
    monkeypatch.setattr(sys, "argv", ["approve_submit.py", job_id])
    rc = approve_submit.main()
    assert rc == 1
    assert not (tmp_path / "jobs" / job_id / "APPROVED_FOR_SUBMIT.json").exists()
