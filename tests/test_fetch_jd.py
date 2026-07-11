"""Tests for scripts/fetch_jd.py — the ADR-0005 slice-4 JD-fetch CLI.

In-process only: no subprocess, no network, no real browser. `sources.liveness._render_page` is
monkeypatched so `fetch_jd.main` never launches Playwright, and `liveness.time.sleep` is
monkeypatched so the courtesy delay never actually blocks.
"""
from __future__ import annotations

import json

import pytest

import fetch_jd
from sources import liveness
from sources.liveness import LivenessResult, RenderedPage


@pytest.fixture(autouse=True)
def _reset_render_clock(monkeypatch):
    monkeypatch.setattr(liveness, "_last_render_at", None)


def _make_job(tmp_path, job_id: str, url: str) -> "object":
    job_dir = tmp_path / "jobs" / job_id
    job_dir.mkdir(parents=True)
    (job_dir / "jd.txt").touch()
    meta = {"id": job_id, "url": url}
    (job_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return job_dir


LIVE_URL = "https://boards.greenhouse.io/acme/jobs/12345"
LIVE_PAGE = RenderedPage(
    title="AI Engineer - Acme",
    text="Role description...\nApply for this job",
    status=200,
)


# --- decide_write (pure policy) ---------------------------------------------------------


def test_decide_write_live_and_empty_writes(tmp_path):
    jd_path = tmp_path / "jd.txt"
    jd_path.touch()
    result = LivenessResult("LIVE", "greenhouse: real posting rendered", LIVE_URL, "T", "body")
    should_write, reason = fetch_jd.decide_write(jd_path, result, overwrite=False)
    assert should_write is True
    assert "writing" in reason


def test_decide_write_nonempty_no_overwrite_refuses(tmp_path):
    jd_path = tmp_path / "jd.txt"
    jd_path.write_text("human-pasted JD", encoding="utf-8")
    result = LivenessResult("LIVE", "greenhouse: real posting rendered", LIVE_URL, "T", "body")
    should_write, reason = fetch_jd.decide_write(jd_path, result, overwrite=False)
    assert should_write is False
    assert "already has content" in reason


def test_decide_write_nonempty_with_overwrite_writes(tmp_path):
    jd_path = tmp_path / "jd.txt"
    jd_path.write_text("human-pasted JD", encoding="utf-8")
    result = LivenessResult("LIVE", "greenhouse: real posting rendered", LIVE_URL, "T", "body")
    should_write, reason = fetch_jd.decide_write(jd_path, result, overwrite=True)
    assert should_write is True


def test_decide_write_dead_refuses(tmp_path):
    jd_path = tmp_path / "jd.txt"
    jd_path.touch()
    result = LivenessResult("DEAD", "posting closed", LIVE_URL)
    should_write, reason = fetch_jd.decide_write(jd_path, result, overwrite=False)
    assert should_write is False
    assert "DEAD" in reason


def test_decide_write_unverifiable_refuses(tmp_path):
    jd_path = tmp_path / "jd.txt"
    jd_path.touch()
    result = LivenessResult("UNVERIFIABLE", "host not allowlisted", LIVE_URL)
    should_write, reason = fetch_jd.decide_write(jd_path, result, overwrite=False)
    assert should_write is False
    assert "UNVERIFIABLE" in reason


def test_decide_write_unverified_refuses(tmp_path):
    jd_path = tmp_path / "jd.txt"
    jd_path.touch()
    result = LivenessResult("UNVERIFIED", "daily render cap exhausted; retry tomorrow", LIVE_URL)
    should_write, reason = fetch_jd.decide_write(jd_path, result, overwrite=False)
    assert should_write is False
    assert "UNVERIFIED" in reason


# --- main(): happy path ------------------------------------------------------------------


def test_main_writes_extracted_text_on_live_and_empty(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(fetch_jd, "ROOT", tmp_path)
    job_dir = _make_job(tmp_path, "2026-01-01__acme__ai-engineer", LIVE_URL)
    monkeypatch.setattr(liveness, "_render_page", lambda _url: LIVE_PAGE)
    monkeypatch.setattr(liveness.time, "sleep", lambda _s: None)

    db_path = tmp_path / "sources.db"
    exit_code = fetch_jd.main(["2026-01-01__acme__ai-engineer", "--db", str(db_path)])

    assert exit_code == 0
    out = capsys.readouterr().out.strip()
    payload = json.loads(out)
    assert payload["verdict"] == "LIVE"
    assert payload["wrote"] is True
    jd_path = job_dir / "jd.txt"
    assert jd_path.read_text(encoding="utf-8") == LIVE_PAGE.text


def test_main_url_defaults_to_meta_json(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(fetch_jd, "ROOT", tmp_path)
    _make_job(tmp_path, "2026-01-01__acme__ai-engineer", LIVE_URL)
    monkeypatch.setattr(liveness, "_render_page", lambda _url: LIVE_PAGE)
    monkeypatch.setattr(liveness.time, "sleep", lambda _s: None)

    db_path = tmp_path / "sources.db"
    exit_code = fetch_jd.main(["2026-01-01__acme__ai-engineer", "--db", str(db_path)])

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out.strip())
    assert payload["url"] == LIVE_URL


def test_main_missing_meta_exits_1(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(fetch_jd, "ROOT", tmp_path)
    db_path = tmp_path / "sources.db"
    exit_code = fetch_jd.main(["2026-01-01__nope__nope", "--db", str(db_path)])
    assert exit_code == 1
    err = capsys.readouterr().err
    assert "not found" in err


def test_main_empty_url_exits_1(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(fetch_jd, "ROOT", tmp_path)
    _make_job(tmp_path, "2026-01-01__acme__ai-engineer", "")
    db_path = tmp_path / "sources.db"
    exit_code = fetch_jd.main(["2026-01-01__acme__ai-engineer", "--db", str(db_path)])
    assert exit_code == 1
    err = capsys.readouterr().err
    assert "no URL" in err or "url" in err


# --- fail-closed: never overwrite human content by default -------------------------------


def test_does_not_overwrite_human_jd(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(fetch_jd, "ROOT", tmp_path)
    job_dir = _make_job(tmp_path, "2026-01-01__acme__ai-engineer", LIVE_URL)
    jd_path = job_dir / "jd.txt"
    jd_path.write_text("human-pasted JD text", encoding="utf-8")
    monkeypatch.setattr(liveness, "_render_page", lambda _url: LIVE_PAGE)
    monkeypatch.setattr(liveness.time, "sleep", lambda _s: None)

    db_path = tmp_path / "sources.db"
    exit_code = fetch_jd.main(["2026-01-01__acme__ai-engineer", "--db", str(db_path)])

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out.strip())
    assert payload["wrote"] is False
    assert jd_path.read_text(encoding="utf-8") == "human-pasted JD text"


def test_overwrite_flag_replaces_content(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(fetch_jd, "ROOT", tmp_path)
    job_dir = _make_job(tmp_path, "2026-01-01__acme__ai-engineer", LIVE_URL)
    jd_path = job_dir / "jd.txt"
    jd_path.write_text("human-pasted JD text", encoding="utf-8")
    monkeypatch.setattr(liveness, "_render_page", lambda _url: LIVE_PAGE)
    monkeypatch.setattr(liveness.time, "sleep", lambda _s: None)

    db_path = tmp_path / "sources.db"
    exit_code = fetch_jd.main(
        ["2026-01-01__acme__ai-engineer", "--db", str(db_path), "--overwrite"]
    )

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out.strip())
    assert payload["wrote"] is True
    assert jd_path.read_text(encoding="utf-8") == LIVE_PAGE.text


# --- gating: writes nothing when verify_lead returns a non-LIVE verdict ------------------


def test_no_write_on_dead(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(fetch_jd, "ROOT", tmp_path)
    job_dir = _make_job(tmp_path, "2026-01-01__acme__ai-engineer", LIVE_URL)
    dead_page = RenderedPage(title="Acme", text="This job is no longer available", status=200)
    monkeypatch.setattr(liveness, "_render_page", lambda _url: dead_page)
    monkeypatch.setattr(liveness.time, "sleep", lambda _s: None)

    db_path = tmp_path / "sources.db"
    exit_code = fetch_jd.main(["2026-01-01__acme__ai-engineer", "--db", str(db_path)])

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out.strip())
    assert payload["verdict"] == "DEAD"
    assert payload["wrote"] is False
    assert (job_dir / "jd.txt").read_text(encoding="utf-8") == ""


def test_no_write_on_unverifiable(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(fetch_jd, "ROOT", tmp_path)
    job_dir = _make_job(tmp_path, "2026-01-01__acme__ai-engineer", LIVE_URL)
    ambiguous_page = RenderedPage(title="", text="", status=200)
    monkeypatch.setattr(liveness, "_render_page", lambda _url: ambiguous_page)
    monkeypatch.setattr(liveness.time, "sleep", lambda _s: None)

    db_path = tmp_path / "sources.db"
    exit_code = fetch_jd.main(["2026-01-01__acme__ai-engineer", "--db", str(db_path)])

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out.strip())
    assert payload["verdict"] == "UNVERIFIABLE"
    assert payload["wrote"] is False
    assert (job_dir / "jd.txt").read_text(encoding="utf-8") == ""


def test_no_write_on_unverified(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(fetch_jd, "ROOT", tmp_path)
    job_dir = _make_job(tmp_path, "2026-01-01__acme__ai-engineer", LIVE_URL)
    monkeypatch.setattr(liveness, "_render_page", lambda _url: LIVE_PAGE)
    monkeypatch.setattr(liveness.time, "sleep", lambda _s: None)
    monkeypatch.setattr(liveness.store, "spend_render", lambda *a, **k: False)

    db_path = tmp_path / "sources.db"
    exit_code = fetch_jd.main(["2026-01-01__acme__ai-engineer", "--db", str(db_path)])

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out.strip())
    assert payload["verdict"] == "UNVERIFIED"
    assert payload["wrote"] is False
    assert (job_dir / "jd.txt").read_text(encoding="utf-8") == ""


def test_non_allowlisted_host_writes_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(fetch_jd, "ROOT", tmp_path)
    url = "https://not-allowlisted.example.com/jobs/1"
    job_dir = _make_job(tmp_path, "2026-01-01__acme__ai-engineer", url)
    monkeypatch.setattr(liveness, "_render_page", lambda _url: LIVE_PAGE)
    monkeypatch.setattr(liveness.time, "sleep", lambda _s: None)

    db_path = tmp_path / "sources.db"
    exit_code = fetch_jd.main(["2026-01-01__acme__ai-engineer", "--db", str(db_path)])

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out.strip())
    assert payload["verdict"] == "UNVERIFIABLE"
    assert "not allowlisted" in payload["reason"]
    assert payload["wrote"] is False
    assert (job_dir / "jd.txt").read_text(encoding="utf-8") == ""


def test_denylisted_host_writes_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(fetch_jd, "ROOT", tmp_path)
    url = "https://jobs.linkedin.com/view/12345"
    job_dir = _make_job(tmp_path, "2026-01-01__acme__ai-engineer", url)
    monkeypatch.setattr(liveness, "_render_page", lambda _url: LIVE_PAGE)
    monkeypatch.setattr(liveness.time, "sleep", lambda _s: None)

    db_path = tmp_path / "sources.db"
    exit_code = fetch_jd.main(["2026-01-01__acme__ai-engineer", "--db", str(db_path)])

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out.strip())
    assert payload["verdict"] == "UNVERIFIABLE"
    assert "permanently excluded" in payload["reason"]
    assert payload["wrote"] is False
    assert (job_dir / "jd.txt").read_text(encoding="utf-8") == ""


# --- does not touch the real db -----------------------------------------------------------


def test_does_not_touch_the_real_db(tmp_path, monkeypatch, capsys):
    real_db = fetch_jd.DEFAULT_DB_PATH
    existed_before = real_db.exists()
    mtime_before = real_db.stat().st_mtime if existed_before else None

    monkeypatch.setattr(fetch_jd, "ROOT", tmp_path)
    _make_job(tmp_path, "2026-01-01__acme__ai-engineer", LIVE_URL)
    monkeypatch.setattr(liveness, "_render_page", lambda _url: LIVE_PAGE)
    monkeypatch.setattr(liveness.time, "sleep", lambda _s: None)

    tmp_db = tmp_path / "sources.db"
    fetch_jd.main(["2026-01-01__acme__ai-engineer", "--db", str(tmp_db)])
    capsys.readouterr()

    assert tmp_db.exists()
    assert real_db.exists() == existed_before
    if existed_before:
        assert real_db.stat().st_mtime == mtime_before
