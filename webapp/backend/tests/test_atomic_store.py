"""Durable-file writes in store.py follow ADR-0008 §3: atomic replace (a reader only ever
sees the previous or the new complete file) and per-job files before the shared tracker, so
an interrupted multi-file mutation leaves a job at worst *ahead* of jobs.json, never torn."""
import json
from pathlib import Path

import pytest

from app import config
from app.services import store
from app.vendor import atomic_io


def _globex_id(client) -> str:
    jobs = client.get("/api/jobs").json()
    return next(j["id"] for j in jobs if j["company"] == "Globex")  # demo job with meta.json


def test_update_status_writes_meta_before_tracker(client, monkeypatch):
    jid = _globex_id(client)
    order: list[str] = []
    real = store.atomic_write_text

    def spy(path, content, encoding="utf-8"):
        order.append(Path(path).name)
        real(path, content, encoding)

    monkeypatch.setattr(store, "atomic_write_text", spy)
    r = client.post(f"/api/jobs/{jid}/status", json={"status": "applied"})
    assert r.status_code == 200
    assert "meta.json" in order and "jobs.json" in order
    assert order.index("meta.json") < order.index("jobs.json")


def test_interrupted_tracker_write_leaves_previous_tracker_complete(client, monkeypatch):
    """Crash between meta.json and jobs.json: tracker keeps its previous complete content
    (never truncated JSON), meta.json is already updated — job ahead of tracker per ADR §3.4."""
    jid = _globex_id(client)
    jobs_path = config.jobs_json_path()
    before = json.loads(jobs_path.read_text(encoding="utf-8"))
    real_replace = atomic_io.os.replace

    def failing_replace(src, dst):
        if Path(dst).name == "jobs.json":
            raise OSError("simulated crash mid-mutation")
        return real_replace(src, dst)

    monkeypatch.setattr(atomic_io.os, "replace", failing_replace)
    with pytest.raises(OSError):
        client.post(f"/api/jobs/{jid}/status", json={"status": "applied"})

    after = json.loads(jobs_path.read_text(encoding="utf-8"))
    assert after == before
    meta = json.loads(store._meta_path(jid).read_text(encoding="utf-8"))
    assert meta["status"] == "applied"


def test_interrupted_artifact_write_preserves_previous_content(client, monkeypatch):
    jid = _globex_id(client)
    store.write_artifact(jid, "cv", "complete v1")

    def boom(src, dst):
        raise OSError("simulated crash")

    monkeypatch.setattr(atomic_io.os, "replace", boom)
    with pytest.raises(OSError):
        store.write_artifact(jid, "cv", "half-written v2 that must never land")
    assert store.read_artifact(jid, "cv") == "complete v1"
