"""Extraction smoke test (A5).

What this proves: the backend package (`app.*`) never depends on the parent repo's `scripts/`
directory being importable (nothing on `sys.path` points at it), and `app.main`'s FastAPI app
boots and answers `/api/health` with 200 against a bespoke data root that is NOT a copy of the
checked-in `demo/` pack — i.e. the `APPLYIT_DATA_ROOT` contract (a `data/jobs.json` + `jobs/` +
`profile/` layout), not demo/'s specific contents, is what the app actually needs at runtime.

What this does NOT prove: it does not build a full isolated copy of `webapp/backend` in a temp
directory and run it there (too heavy for a unit test, and duplicates what the real S6 export
script + its own test would check). It runs inside this repo checkout, using the app's normal
import path; the sys.path assertion below is what stands in for "no vendored-code drift back
into scripts/" at the import-graph level. See `test_vendor_sync.py` for the complementary
byte-identity check on the vendored copies themselves.
"""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

from app import config


def test_no_scripts_dir_on_sys_path():
    """An extracted webapp/backend would not ship the parent repo's scripts/ directory, so the
    import graph must never rely on it being on sys.path. Proves the vendoring in
    app/vendor/ is load-bearing, not just decorative."""
    scripts_dir = (config.REPO_ROOT / "scripts").resolve()
    on_path = [p for p in sys.path if p and Path(p).resolve() == scripts_dir]
    assert on_path == [], f"scripts/ must never be on sys.path, found: {on_path}"


def test_boots_against_a_bespoke_data_root_outside_the_repo(tmp_path, monkeypatch):
    """A minimal, hand-built data root (not a copy of demo/) proves create_app()/health rely
    only on the documented data_root() layout contract, not on demo/'s specific sample content
    — the shape an extraction's bundled data pack would have to satisfy."""
    data_root = tmp_path / "standalone_data_root"
    (data_root / "data").mkdir(parents=True)
    (data_root / "jobs").mkdir()
    (data_root / "profile").mkdir()
    (data_root / "data" / "jobs.json").write_text("[]", encoding="utf-8")

    monkeypatch.setenv("APPLYIT_DATA_ROOT", str(data_root))
    monkeypatch.setenv("APPLYIT_DB_PATH", str(tmp_path / "extraction_smoke.db"))

    from app.main import app as fastapi_app

    with TestClient(fastapi_app) as c:
        r = c.get("/api/health")
        assert r.status_code == 200
        body = r.json()
        assert "mode" in body
        assert body["data_root"] == str(data_root.resolve())
