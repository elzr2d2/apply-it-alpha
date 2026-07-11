"""Tests for scripts/verify_lead.py — the ADR-0005 slice-3 CLI wrapper.

In-process only: no subprocess, no network, no real browser. The `sources.liveness._render_page`
seam is monkeypatched so `verify_lead.main` never launches Playwright.
"""
from __future__ import annotations

import json

import pytest

import verify_lead
from sources import liveness
from sources.liveness import RenderedPage


@pytest.fixture(autouse=True)
def _reset_render_clock(monkeypatch):
    monkeypatch.setattr(liveness, "_last_render_at", None)


def test_main_prints_liveness_result_json(tmp_path, monkeypatch, capsys):
    db_path = tmp_path / "sources.db"
    url = "https://boards.greenhouse.io/acme/jobs/12345"

    page = RenderedPage(
        title="AI Engineer - Acme",
        text="Role description...\nApply for this job",
        status=200,
    )
    monkeypatch.setattr(liveness, "_render_page", lambda _url: page)
    monkeypatch.setattr(liveness.time, "sleep", lambda _s: None)

    exit_code = verify_lead.main(["--db", str(db_path), url])

    assert exit_code == 0
    out = capsys.readouterr().out.strip()
    payload = json.loads(out)
    assert payload["verdict"] == "LIVE"
    assert payload["reason"]
    assert payload["url"] == url
    assert db_path.exists()


def test_main_missing_url_exits_nonzero():
    with pytest.raises(SystemExit) as exc_info:
        verify_lead.main([])
    assert exc_info.value.code != 0


def test_main_does_not_touch_the_real_db(tmp_path, monkeypatch, capsys):
    real_db = verify_lead.DEFAULT_DB_PATH
    existed_before = real_db.exists()
    mtime_before = real_db.stat().st_mtime if existed_before else None

    tmp_db = tmp_path / "sources.db"
    url = "https://boards.greenhouse.io/acme/jobs/99999"
    page = RenderedPage(title="Ambiguous Page", text="Nothing conclusive.", status=200)
    monkeypatch.setattr(liveness, "_render_page", lambda _url: page)
    monkeypatch.setattr(liveness.time, "sleep", lambda _s: None)

    verify_lead.main(["--db", str(tmp_db), url])
    capsys.readouterr()

    assert tmp_db.exists()
    assert real_db.exists() == existed_before
    if existed_before:
        assert real_db.stat().st_mtime == mtime_before
