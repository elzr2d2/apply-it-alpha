"""POST /api/triage, /api/render, /api/status, /api/cv-master/{stage,commit} — Slices 4-5 of
.planning/UI-BUILD-PLAN.md. All writes are sandboxed (ROOT patched to tmp_path); this file never
touches the real jobs/, data/, or profile/.
"""
import inspect
import json
import threading
from http.client import HTTPConnection

import pytest

import add_job
import server
from helpers import write_meta, write_tracker, read_json

JID = "2026-01-01__acme__ai-engineer"

CV_TEXT = "# Jordan Rivers\n\n## Summary\nSome truthful summary.\n"


@pytest.fixture
def running_server(sandbox):
    handler_cls = server.make_handler(server.ROUTES, server.POST_ROUTES)
    httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield httpd.server_address
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def _post_json(address, path, payload):
    conn = HTTPConnection(*address, timeout=5)
    try:
        body = json.dumps(payload).encode("utf-8")
        conn.request("POST", path, body=body, headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        return resp.status, json.loads(resp.read().decode("utf-8"))
    finally:
        conn.close()


def _get(address, path):
    conn = HTTPConnection(*address, timeout=5)
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        return resp.status, resp.read().decode("utf-8")
    finally:
        conn.close()


def base_meta(job_id=JID, **overrides):
    meta = {"id": job_id, "company": "C", "role": "R", "status": "found",
            "status_history": [{"status": "found", "date": "2026-01-01"}]}
    meta.update(overrides)
    return meta


def test_index_serves_private_dashboard_payload_from_memory(running_server, sandbox):
    profile_dir = sandbox / "profile"
    profile_dir.mkdir(parents=True)
    (profile_dir / "cv_master.md").write_text("Private master CV body", encoding="utf-8")
    write_tracker(sandbox, [{"id": JID, "company": "C", "role": "R", "status": "found"}])

    status, body = _get(running_server, "/")

    assert status == 200
    assert "Private master CV body" in body
    assert not (sandbox / "dashboard" / "index.html").exists()


# --- /api/triage --------------------------------------------------------------------------

def test_triage_lands_job_at_found_via_add_job(running_server, sandbox):
    status, body = _post_json(running_server, "/api/triage", {
        "company": "Acme Corp", "role": "AI Engineer", "url": "https://example.com/job",
        "source": "test",
    })
    assert status == 200
    assert body["status"] == "found"
    job_id = body["job_id"]

    meta = read_json(sandbox / "jobs" / job_id / "meta.json")
    assert meta["company"] == "Acme Corp"
    assert meta["role"] == "AI Engineer"
    assert meta["status"] == "found"

    tracker = read_json(sandbox / "data" / "jobs.json")
    assert any(j["id"] == job_id for j in tracker)


@pytest.mark.parametrize("payload", [
    {"role": "AI Engineer"},
    {"company": "Acme"},
    {"company": "", "role": "AI Engineer"},
    {"company": "Acme", "role": "  "},
    {},
])
def test_triage_missing_fields_returns_400(running_server, sandbox, payload):
    status, body = _post_json(running_server, "/api/triage", payload)
    assert status == 400
    assert "error" in body


def test_triage_path_never_references_network_apis():
    # Static proof, not a fragile runtime monkeypatch: add_job.py (the module do_triage calls
    # into) contains no reference to any network-capable API at all.
    src = inspect.getsource(add_job)
    for forbidden in ("requests", "urllib", "http.client", "socket."):
        assert forbidden not in src, f"add_job.py references {forbidden!r}"


# --- /api/add --------------------------------------------------------------------------------

def test_add_lands_job_at_found_via_add_job(running_server, sandbox):
    status, body = _post_json(running_server, "/api/add", {
        "company": "Acme Corp", "role": "AI Engineer", "url": "https://example.com/job",
    })
    assert status == 200
    assert body["status"] == "found"
    job_id = body["job_id"]

    meta = read_json(sandbox / "jobs" / job_id / "meta.json")
    assert meta["company"] == "Acme Corp"
    assert meta["role"] == "AI Engineer"
    assert meta["status"] == "found"

    tracker = read_json(sandbox / "data" / "jobs.json")
    assert any(j["id"] == job_id for j in tracker)


@pytest.mark.parametrize("payload", [
    {"role": "AI Engineer"},
    {"company": "Acme"},
    {"company": "", "role": "AI Engineer"},
    {"company": "Acme", "role": "  "},
    {},
])
def test_add_missing_fields_returns_400(running_server, sandbox, payload):
    status, body = _post_json(running_server, "/api/add", payload)
    assert status == 400
    assert "error" in body


# --- /api/render ---------------------------------------------------------------------------

def _seed_job_for_render(sandbox, job_id=JID, truth_audit=None, cv_text=CV_TEXT):
    job_dir = sandbox / "jobs" / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    meta = base_meta(job_id)
    if truth_audit is not None:
        meta["truth_audit"] = truth_audit
    (job_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    if cv_text is not None:
        (job_dir / "cv_tailored.md").write_text(cv_text, encoding="utf-8")
    return job_dir


def test_render_without_truth_audit_returns_409(running_server, sandbox):
    _seed_job_for_render(sandbox, truth_audit=None)
    status, body = _post_json(running_server, "/api/render", {"job_id": JID})
    assert status == 409
    assert body["error"] == "truth audit not PASS"


def test_render_with_failed_truth_audit_still_returns_409(running_server, sandbox):
    _seed_job_for_render(sandbox, truth_audit="FAIL")
    status, _body = _post_json(running_server, "/api/render", {"job_id": JID})
    assert status == 409


def test_render_exports_when_truth_audit_passes(running_server, sandbox, monkeypatch):
    _seed_job_for_render(sandbox, truth_audit="PASS")
    # Fake paths must resolve under ROOT (sandbox) since the handler reports paths relative to it.
    fake_docx = sandbox / "cv_tailored.docx"
    fake_pdf = sandbox / "cv_tailored.pdf"
    fake_docx.write_bytes(b"docx")
    fake_pdf.write_bytes(b"pdf")
    monkeypatch.setattr(server.render, "render", lambda md_path, out_dir=None: (fake_docx, fake_pdf))

    status, body = _post_json(running_server, "/api/render", {"job_id": JID})
    assert status == 200
    assert body["docx"] == "cv_tailored.docx"
    assert body["pdf"] == "cv_tailored.pdf"


def test_render_honest_integration_produces_real_files(running_server, sandbox):
    # One cheap, non-monkeypatched run through the real renderer (fpdf2/python-docx are pure
    # Python, no external services) to prove the wiring end-to-end, not just the seam.
    _seed_job_for_render(sandbox, truth_audit="PASS")
    status, body = _post_json(running_server, "/api/render", {"job_id": JID})
    assert status == 200
    assert (sandbox / body["docx"]).exists()
    assert (sandbox / body["pdf"]).exists()


@pytest.mark.parametrize("bad_job_id", ["../../etc/passwd", "a/b", "a\\b", ".."])
def test_render_rejects_path_traversal_job_id(running_server, sandbox, bad_job_id):
    status, body = _post_json(running_server, "/api/render", {"job_id": bad_job_id})
    assert status == 400
    assert body["error"] == "invalid job_id"


def test_render_404_when_job_missing(running_server, sandbox):
    status, body = _post_json(running_server, "/api/render", {"job_id": "no-such-job"})
    assert status == 404


def test_render_404_when_cv_missing(running_server, sandbox):
    _seed_job_for_render(sandbox, truth_audit="PASS", cv_text=None)
    status, body = _post_json(running_server, "/api/render", {"job_id": JID})
    assert status == 404


# --- /api/status ---------------------------------------------------------------------------

def _seed_status_job(sandbox, job_id=JID):
    meta = base_meta(job_id)
    write_meta(sandbox, job_id, meta)
    write_tracker(sandbox, [meta])


def test_status_valid_transition_updates_tracker(running_server, sandbox):
    _seed_status_job(sandbox)
    status, body = _post_json(running_server, "/api/status", {"job_id": JID, "status": "applied"})
    assert status == 200
    assert body["status"] == "applied"

    meta = read_json(sandbox / "jobs" / JID / "meta.json")
    assert meta["status"] == "applied"
    tracker = read_json(sandbox / "data" / "jobs.json")
    assert tracker[0]["status"] == "applied"


def test_status_in_process_drop_sets_waiting(running_server, sandbox):
    # Kanban's "In Process" column maps to "waiting" (.planning/SLICE2-KANBAN-PLAN.md §4).
    _seed_status_job(sandbox)  # base_meta() defaults to status "found"
    status, body = _post_json(running_server, "/api/status", {"job_id": JID, "status": "waiting"})
    assert status == 200
    assert body["status"] == "waiting"

    meta = read_json(sandbox / "jobs" / JID / "meta.json")
    assert meta["status"] == "waiting"
    tracker = read_json(sandbox / "data" / "jobs.json")
    assert tracker[0]["status"] == "waiting"


def test_status_backward_move_allowed(running_server, sandbox):
    # Kanban drag-back (e.g. Applied -> To Apply) must persist, not be rejected as a regression.
    meta = base_meta(status="applied")
    write_meta(sandbox, JID, meta)
    write_tracker(sandbox, [meta])

    status, body = _post_json(running_server, "/api/status", {"job_id": JID, "status": "to_apply"})
    assert status == 200
    assert body["status"] == "to_apply"

    updated_meta = read_json(sandbox / "jobs" / JID / "meta.json")
    assert updated_meta["status"] == "to_apply"
    tracker = read_json(sandbox / "data" / "jobs.json")
    assert tracker[0]["status"] == "to_apply"


def test_status_invalid_status_returns_400(running_server, sandbox):
    _seed_status_job(sandbox)
    status, body = _post_json(running_server, "/api/status", {"job_id": JID, "status": "banana"})
    assert status == 400


def test_status_missing_job_returns_404(running_server, sandbox):
    status, body = _post_json(running_server, "/api/status", {"job_id": "no-such-job", "status": "applied"})
    assert status == 404


def test_status_missing_fields_returns_400(running_server, sandbox):
    status, body = _post_json(running_server, "/api/status", {"job_id": JID})
    assert status == 400


# --- /api/cv-master/stage + /api/cv-master/commit -------------------------------------------

def _master_path(sandbox):
    return sandbox / "profile" / "cv_master.md"


def _pending_path(sandbox):
    return sandbox / server.PENDING_MASTER_REL


def test_stage_never_writes_real_master(running_server, sandbox):
    status, body = _post_json(running_server, "/api/cv-master/stage", {"content": CV_TEXT})
    assert status == 200
    assert body["ok"] is True
    assert "Summary" in body["headings"]

    assert not _master_path(sandbox).exists()
    assert _pending_path(sandbox).read_text(encoding="utf-8") == CV_TEXT


def test_stage_rejects_empty_content(running_server, sandbox):
    status, body = _post_json(running_server, "/api/cv-master/stage", {"content": ""})
    assert status == 400
    assert not _pending_path(sandbox).exists()


def test_stage_rejects_content_with_no_headings(running_server, sandbox):
    status, body = _post_json(running_server, "/api/cv-master/stage", {"content": "just text"})
    assert status == 400
    assert not _pending_path(sandbox).exists()


def test_commit_requires_confirmed_true(running_server, sandbox):
    _post_json(running_server, "/api/cv-master/stage", {"content": CV_TEXT})
    status, body = _post_json(running_server, "/api/cv-master/commit", {})
    assert status == 400
    assert not _master_path(sandbox).exists()


def test_commit_requires_prior_stage(running_server, sandbox):
    status, body = _post_json(running_server, "/api/cv-master/commit", {"confirmed": True})
    assert status == 400
    assert "staged" in body["error"]


def test_commit_writes_master_and_clears_pending(running_server, sandbox):
    stage_status, _ = _post_json(running_server, "/api/cv-master/stage", {"content": CV_TEXT})
    assert stage_status == 200

    status, body = _post_json(running_server, "/api/cv-master/commit", {"confirmed": True})
    assert status == 200
    assert _master_path(sandbox).read_text(encoding="utf-8") == CV_TEXT
    assert not _pending_path(sandbox).exists()
    assert body["master"].replace("\\", "/") == "profile/cv_master.md"
