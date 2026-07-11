"""First-run bootstrap (S5 slice B). Covers: the new default data root, `_bootstrap_data_root()`
scaffolding a fresh/partial root, the never-overwrite guarantee, and the master-CV gate roundtrip
against that default root. Follows the env-hygiene convention in `test_extraction_smoke.py`: no
changes to conftest.py or the existing test files, everything here sets its own env via
monkeypatch + tmp_path so it never touches a real checkout.
"""
from __future__ import annotations

import json

from fastapi.testclient import TestClient

from app import config


def test_default_data_root_is_webapp_data(monkeypatch):
    """With no APPLYIT_DATA_ROOT override, the active root is <repo>/webapp/data (S5: no more
    runtime dependency on demo/)."""
    monkeypatch.delenv("APPLYIT_DATA_ROOT", raising=False)
    assert config.data_root() == (config.REPO_ROOT / "webapp" / "data").resolve()


def test_fresh_root_boots_to_empty_skeleton_and_blank_cv_master(tmp_path, monkeypatch):
    """A brand-new, empty root: booting the app creates data/jobs.json + jobs/ + profile/, the
    job board is empty, and cv-master reads back as {"content": ""} (no template seeding — the
    fresh-user path is Profile-page paste-in, never an auto-loaded `.example` fallback)."""
    data_root = tmp_path / "fresh_root"
    monkeypatch.setenv("APPLYIT_DATA_ROOT", str(data_root))
    monkeypatch.setenv("APPLYIT_DB_PATH", str(tmp_path / "fresh.db"))
    monkeypatch.setenv("APPLYIT_USAGE_LOG", str(tmp_path / "usage.jsonl"))

    from app.main import app as fastapi_app
    from app.services import pipeline
    pipeline.LIVE = False

    with TestClient(fastapi_app) as c:
        assert (data_root / "data" / "jobs.json").exists()
        assert json.loads((data_root / "data" / "jobs.json").read_text(encoding="utf-8")) == []
        assert (data_root / "jobs").is_dir()
        assert (data_root / "profile").is_dir()

        health = c.get("/api/health").json()
        assert health["data_root"] == str(data_root.resolve())
        assert health["mode"] == "mock"

        jobs = c.get("/api/jobs").json()
        assert jobs == []

        cv = c.get("/api/profile/cv-master").json()
        assert cv == {"content": ""}


def test_bootstrap_never_overwrites_existing_jobs_json(tmp_path, monkeypatch):
    """A jobs.json that already has real content (a pre-existing/real root, or a fixture) must
    survive repeated boots untouched — the sentinel guarantee that protects demo/, test fixtures,
    and real roots from being clobbered back to an empty skeleton."""
    data_root = tmp_path / "existing_root"
    (data_root / "data").mkdir(parents=True)
    (data_root / "jobs").mkdir()
    (data_root / "profile").mkdir()
    sentinel = json.dumps([{"id": "sentinel-job", "company": "DoNotOverwrite"}])
    (data_root / "data" / "jobs.json").write_text(sentinel, encoding="utf-8")

    monkeypatch.setenv("APPLYIT_DATA_ROOT", str(data_root))
    monkeypatch.setenv("APPLYIT_DB_PATH", str(tmp_path / "existing.db"))
    monkeypatch.setenv("APPLYIT_USAGE_LOG", str(tmp_path / "usage.jsonl"))

    from app.main import app as fastapi_app
    from app.services import pipeline
    pipeline.LIVE = False

    with TestClient(fastapi_app):
        pass  # lifespan runs bootstrap on entry/exit of the context manager

    assert (data_root / "data" / "jobs.json").read_text(encoding="utf-8") == sentinel


def test_bootstrap_fills_in_partial_skeleton(tmp_path, monkeypatch):
    """Root already exists with SOME of the expected subdirs (e.g. `jobs/` present, `profile/`
    and `data/` missing) — bootstrap must still fill in exactly the missing pieces, without
    disturbing what's already there."""
    data_root = tmp_path / "partial_root"
    data_root.mkdir()
    jobs_subdir = data_root / "jobs" / "2026-01-01__acme__engineer"
    jobs_subdir.mkdir(parents=True)
    (jobs_subdir / "jd.txt").write_text("existing job artifact", encoding="utf-8")
    # data/ and profile/ deliberately absent

    monkeypatch.setenv("APPLYIT_DATA_ROOT", str(data_root))
    monkeypatch.setenv("APPLYIT_DB_PATH", str(tmp_path / "partial.db"))
    monkeypatch.setenv("APPLYIT_USAGE_LOG", str(tmp_path / "usage.jsonl"))

    from app.main import app as fastapi_app
    from app.services import pipeline
    pipeline.LIVE = False

    with TestClient(fastapi_app) as c:
        assert (data_root / "data" / "jobs.json").exists()
        assert json.loads((data_root / "data" / "jobs.json").read_text(encoding="utf-8")) == []
        assert (data_root / "profile").is_dir()
        # the pre-existing artifact under jobs/ is untouched
        assert (jobs_subdir / "jd.txt").read_text(encoding="utf-8") == "existing job artifact"

        health = c.get("/api/health").json()
        assert health["data_root"] == str(data_root.resolve())


def test_master_cv_gate_roundtrip_against_default_root(tmp_path, monkeypatch):
    """Stage -> commit against a fresh instance of the new default-shaped root: proves the
    gate (invariant 4) still works once webapp/data/ (not demo/) is the active root."""
    data_root = tmp_path / "gate_root"
    monkeypatch.setenv("APPLYIT_DATA_ROOT", str(data_root))
    monkeypatch.setenv("APPLYIT_DB_PATH", str(tmp_path / "gate.db"))
    monkeypatch.setenv("APPLYIT_USAGE_LOG", str(tmp_path / "usage.jsonl"))

    from app.main import app as fastapi_app
    from app.services import pipeline
    pipeline.LIVE = False

    with TestClient(fastapi_app) as c:
        content = "# Jane Doe\n\n## Experience\n\n- Did a thing\n"

        # commit without staging first is refused
        r = c.post("/api/profile/cv-master/commit", json={"confirmed": True})
        assert r.status_code == 400

        # commit without confirmation is refused (invariant 4), even once staged
        stage_resp = c.post("/api/profile/cv-master/stage", json={"content": content})
        assert stage_resp.status_code == 200
        r = c.post("/api/profile/cv-master/commit", json={"confirmed": False})
        assert r.status_code == 400

        commit_resp = c.post("/api/profile/cv-master/commit", json={"confirmed": True})
        assert commit_resp.status_code == 200

        cv = c.get("/api/profile/cv-master").json()
        assert cv["content"] == content
        assert (data_root / "profile" / "cv_master.md").read_text(encoding="utf-8") == content
