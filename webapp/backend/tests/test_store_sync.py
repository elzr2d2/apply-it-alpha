"""sync_jobs stat-signature gate (kill O(N)-per-read resync)."""
import json

from app.services import store


def test_sync_jobs_skips_when_files_unchanged(client, monkeypatch):
    """Second read with unchanged files must not re-upsert rows."""
    client.get("/api/jobs")            # first read: full sync populates the mirror
    calls = []
    monkeypatch.setattr(store, "upsert_job",
                        lambda conn, job: calls.append(job["id"]))
    client.get("/api/jobs")            # unchanged files -> gated, no upserts
    assert calls == []


def test_sync_jobs_resyncs_after_meta_write(client, tmp_data_root):
    """Touching a meta.json must invalidate the gate and refresh the mirror row."""
    jobs = client.get("/api/jobs").json()
    jid = next(j["id"] for j in jobs if j["company"] == "Globex")  # the demo job with meta.json
    meta_path = store._meta_path(jid)
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["notes"] = "out-of-band edit"
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")

    refreshed = client.get("/api/jobs").json()   # gate sees new mtime/size -> resync
    assert any(j["id"] == jid for j in refreshed)
