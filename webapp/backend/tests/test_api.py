"""Route + bridge + diff + adjust behavior tests (Stages 2-7)."""
from app.db import connect
from app.services import diffing, pipeline, store


def test_board_lists_demo_jobs_with_columns(client):
    jobs = client.get("/api/jobs").json()
    assert len(jobs) == 6
    cols = {j["column"] for j in jobs}
    # demo spans multiple pipeline stages
    assert {"Offer", "Interview", "Applied", "Skipped"} & cols
    globex = next(j for j in jobs if j["company"] == "Globex")
    assert globex["column"] in ("Ready to Submit", "Tailoring")
    assert globex["readiness"]["cv"] is True


def test_doc_readiness_uses_stat_not_read(client, monkeypatch):
    """Board readiness flags must not read artifact contents."""
    from app.services import store

    def boom(job_id, kind):
        raise AssertionError("doc_readiness must not read artifact bodies")

    monkeypatch.setattr(store, "read_artifact", boom)
    resp = client.get("/api/jobs")
    assert resp.status_code == 200
    assert any(j["readiness"]["cv"] for j in resp.json())   # demo pack has tailored CVs


def test_status_bump_roundtrips_to_file(client):
    jobs = client.get("/api/jobs").json()
    jid = next(j["id"] for j in jobs if j["status"] == "found")
    r = client.post(f"/api/jobs/{jid}/status", json={"status": "to_apply"})
    assert r.status_code == 200 and r.json()["status"] == "to_apply"
    # re-read: persisted
    again = next(j for j in client.get("/api/jobs").json() if j["id"] == jid)
    assert again["status"] == "to_apply"


def test_review_payload_scores_and_claims(client):
    jobs = client.get("/api/jobs").json()
    jid = next(j["id"] for j in jobs if j["company"] == "Globex")
    rv = client.get(f"/api/jobs/{jid}/review").json()
    assert rv["match_score"] == 78
    assert rv["cv_score_after"] is not None and 0 <= rv["cv_score_after"] <= 100
    assert isinstance(rv["claims"], list) and rv["claims"]
    assert rv["artifacts"]["cv"]


def test_diff_engine_structured_ops():
    r = diffing.diff_text("- a\n- b\n- c", "- a\n- c\n- d")
    tags = [o.op for o in r.ops]
    assert "equal" in tags
    assert r.added or r.removed or r.rewritten


def test_adjust_produces_proposed_revision_and_diff(client):
    jobs = client.get("/api/jobs").json()
    jid = next(j["id"] for j in jobs if j["company"] == "Globex")
    r = client.post(f"/api/jobs/{jid}/adjust", params={"kind": "cv"},
                    json={"message": "emphasise python and fastapi"})
    assert r.status_code == 200
    body = r.json()
    assert body["truth_audit"] == "PASS"          # reorder-only stays truthful
    assert body["revision"]["applied"] is False    # proposed, not applied
    assert "ops" in body["diff"]


def test_adjust_reorder_is_truthful():
    base = "## X\n- python skill\n- java skill\n"
    new, _ = pipeline.propose_adjustment(base, "emphasise python")
    assert pipeline.audit_reorder(base, new) == "PASS"
    # a fabricated line must FAIL the audit
    assert pipeline.audit_reorder(base, base + "\n- rust skill (invented)") == "FAIL"


def test_review_diff_defaults_to_master_vs_tailored(client):
    """Fresh job, no from/to given: the default diff must be a REAL master -> tailored comparison
    (rev_no 0 = master baseline), not a trivial rev1<->rev1 self-diff."""
    jobs = client.get("/api/jobs").json()
    jid = next(j["id"] for j in jobs if j["company"] == "Globex")
    r = client.get(f"/api/jobs/{jid}/diff", params={"kind": "cv"})
    assert r.status_code == 200
    body = r.json()
    assert body["from_rev"] == 0
    non_equal = [o for o in body["ops"] if o["op"] != "equal"]
    assert non_equal, "expected at least one non-equal op between master and tailored CV"


def test_apply_invariant_tailored_draft_stays_rev_no_1(client):
    """The apply route re-audits against rev_no 1; that must still be the tailored draft, not the
    newly-seeded master baseline."""
    jobs = client.get("/api/jobs").json()
    jid = next(j["id"] for j in jobs if j["company"] == "Globex")
    # trigger baseline seeding via the API (same path the review page takes)
    client.get(f"/api/jobs/{jid}/diff", params={"kind": "cv"})

    conn = connect()
    tailored_on_disk = store.read_artifact(jid, "cv")
    rev1 = store.get_revision_by_no(conn, jid, "cv", 1)
    assert rev1 is not None
    assert rev1["content_md"] == tailored_on_disk
    rev0 = store.get_revision_by_no(conn, jid, "cv", 0)
    assert rev0 is not None
    assert rev0["content_md"] != rev1["content_md"]


def test_intake_parse_heuristic(client):
    r = client.post("/api/intake/parse",
                    json={"text": "Remote AI Engineer in Israel, score above 70, python fastapi, no PHP"})
    f = r.json()
    assert f["remote"] == "remote"
    assert f["min_score"] == 70
    assert "python" in f["keywords"]
