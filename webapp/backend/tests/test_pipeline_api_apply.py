"""B1: api-mode apply/render/adjust coverage; B-opt: a human Apply of a PASS revision promotes
the job-level truth_audit field (`store.set_truth_audit`, wired in
`routers/revisions.py:apply_revision`) so the render gate opens for a fresh created-from-JD job.

Same idioms as `test_pipeline_api.py` (read, not edited): `app.services.ai.complete` is
monkeypatched at its source -- NO network call, NO real `anthropic` import reachable. This file
never sets `APPLYIT_AI_MODE=api` outside an individual test's monkeypatch scope.
"""
import json

from app.db import connect
from app.services import ai, pipeline, store

# A marker string that cannot appear in the demo master CV -- used to build an unsupported draft
# without hardcoding call order (mirrors test_pipeline_api.py's FABRICATED_MARKER).
FABRICATED_MARKER = "Quantum Neural Blockchain Synergy"

SUPPORTED_DRAFT = (
    "## PROFESSIONAL EXPERIENCE\n\n"
    "- AI Automation Engineer at NimbusWorks, building agentic AI workflows.\n"
)
FABRICATED_DRAFT = (
    "## PROFESSIONAL EXPERIENCE\n\n"
    f"- Led the {FABRICATED_MARKER} initiative at NimbusWorks.\n"
)


def _fake_complete(draft_text: str):
    """One fake serves both api-mode calls: the drafting call (returns `draft_text`) and the
    separate truth-audit judge call (identified by the fixed prompt tail
    `truth_audit._build_prompt` always ends with)."""
    def _fake(prompt, *, system=None, max_tokens=1024, usage_sink=None, model=None):
        if "Verdict (PASS or FAIL only)" in prompt:
            return "FAIL" if FABRICATED_MARKER in prompt else "PASS"
        return draft_text
    return _fake


def _set_api_mode(monkeypatch) -> None:
    """Flip the pipeline to api mode for exactly this test; monkeypatch restores both attributes
    automatically at teardown so no test can leak api mode into another."""
    monkeypatch.setenv("APPLYIT_AI_MODE", "api")  # truth_audit.verdict_for_current_mode reads this
    monkeypatch.setattr(pipeline, "MODE", "api")
    monkeypatch.setattr(pipeline, "LIVE", True)


def _new_job(client) -> str:
    """A fresh job scaffolded through the real intake endpoint -- its truth_audit starts unset
    (None), never PASS, before any apply."""
    r = client.post("/api/jobs", json={
        "company": "Acme Test Co", "role": "Widget Engineer",
        "jd_text": "Widget Engineer role. Build agentic automation and lifecycle hooks.",
    })
    assert r.status_code == 200
    return r.json()["job_id"]


def _events(client, job_id: str, stage: str) -> list[dict]:
    """POST /run/{stage} and parse the SSE body into a list of {step, agent, status, message}."""
    r = client.post(f"/api/jobs/{job_id}/run/{stage}")
    assert r.status_code == 200
    events = []
    for block in r.text.split("\n\n"):
        for line in block.splitlines():
            if line.startswith("data: "):
                events.append(json.loads(line[len("data: "):]))
    return events


# ---- 1. apply happy path: disk write + revision.applied + job-level promotion --------------

def test_apply_writes_artifact_and_promotes_job_truth_audit(client, monkeypatch):
    _set_api_mode(monkeypatch)
    monkeypatch.setattr(ai, "complete", _fake_complete(SUPPORTED_DRAFT))
    jid = _new_job(client)

    _events(client, jid, "tailor")  # generates + stores a PROPOSED PASS revision

    conn = connect()
    job_before = store.get_job(conn, jid)
    assert job_before["truth_audit"] != "PASS"  # not yet promoted

    revs = store.list_revisions(conn, jid, "cv")
    assert len(revs) == 1
    rev = revs[0]
    assert rev["applied"] == 0
    assert rev["truth_audit"] == "PASS"

    apply_r = client.post(f"/api/jobs/{jid}/revisions/{rev['id']}/apply")
    assert apply_r.status_code == 200
    body = apply_r.json()
    assert body["applied"] is True
    assert body["truth_audit"] == "PASS"

    # artifact written to disk
    assert store.read_artifact(jid, "cv") == SUPPORTED_DRAFT

    # revision row flipped to applied
    applied_rev = store.get_revision(conn, rev["id"])
    assert applied_rev["applied"] == 1

    # job-level truth_audit promoted (B-opt) -- the render gate reads this field
    job_after = store.get_job(conn, jid)
    assert job_after["truth_audit"] == "PASS"


# ---- 2. render works after apply (was 409 before B-opt) -------------------------------------

def test_render_succeeds_after_apply(client, monkeypatch):
    _set_api_mode(monkeypatch)
    monkeypatch.setattr(ai, "complete", _fake_complete(SUPPORTED_DRAFT))
    jid = _new_job(client)

    _events(client, jid, "tailor")
    conn = connect()
    rev = store.list_revisions(conn, jid, "cv")[0]

    apply_r = client.post(f"/api/jobs/{jid}/revisions/{rev['id']}/apply")
    assert apply_r.status_code == 200

    render_r = client.post(f"/api/jobs/{jid}/render")
    assert render_r.status_code == 200
    payload = render_r.json()
    assert payload["docx"].endswith(".docx")
    assert payload["pdf"].endswith(".pdf")


# ---- 3. adjust flow: reorder -> new proposed revision re-audited -> apply -> promotion again --

def test_adjust_then_apply_writes_and_promotes_again(client, monkeypatch):
    _set_api_mode(monkeypatch)
    monkeypatch.setattr(ai, "complete", _fake_complete(SUPPORTED_DRAFT))
    jid = _new_job(client)

    _events(client, jid, "tailor")  # first proposed draft
    conn = connect()
    first_rev = store.list_revisions(conn, jid, "cv")[0]
    apply_r = client.post(f"/api/jobs/{jid}/revisions/{first_rev['id']}/apply")
    assert apply_r.status_code == 200
    assert store.get_job(conn, jid)["truth_audit"] == "PASS"

    # adjust: NL change request -> new PROPOSED revision, re-audited (still api mode -> live
    # audit call goes through the same monkeypatched fake, which returns PASS here)
    adjust_r = client.post(f"/api/jobs/{jid}/adjust", json={"message": "emphasise agentic AI"})
    assert adjust_r.status_code == 200
    adjust_body = adjust_r.json()
    assert adjust_body["truth_audit"] == "PASS"
    assert adjust_body["revision"]["applied"] is False

    revs = store.list_revisions(conn, jid, "cv")
    assert len(revs) == 2
    new_rev = revs[-1]
    assert new_rev["applied"] == 0
    assert new_rev["truth_audit"] == "PASS"

    apply2_r = client.post(f"/api/jobs/{jid}/revisions/{new_rev['id']}/apply")
    assert apply2_r.status_code == 200
    assert apply2_r.json()["truth_audit"] == "PASS"

    # disk now holds the newly-applied (adjusted) content
    assert store.read_artifact(jid, "cv") == new_rev["content_md"]
    applied_new_rev = store.get_revision(conn, new_rev["id"])
    assert applied_new_rev["applied"] == 1

    # job-level truth_audit still PASS (promoted again, not merely left over from the first apply)
    assert store.get_job(conn, jid)["truth_audit"] == "PASS"


# ---- apply-gate ground truth is the MASTER CV in api mode, never rev_no 1 (S4 catch #6) -----

def test_apply_later_revision_audits_against_master_not_first_draft(client, monkeypatch):
    """Live-run scenario: rev 1 is a bad (e.g. truncated) pipeline draft; rev 2 is a complete,
    supported draft. The apply gate must audit rev 2 against the MASTER CV -- with rev 1 as
    ground truth the deterministic pre-gate false-FAILed a perfectly truthful draft."""
    _set_api_mode(monkeypatch)
    monkeypatch.setattr(ai, "complete", _fake_complete(FABRICATED_DRAFT))
    jid = _new_job(client)
    _events(client, jid, "tailor")  # rev 1: fabricated -> FAIL, stays proposed

    monkeypatch.setattr(ai, "complete", _fake_complete(SUPPORTED_DRAFT))
    _events(client, jid, "tailor")  # rev 2: supported -> PASS

    conn = connect()
    revs = store.list_revisions(conn, jid, "cv")
    assert [r["truth_audit"] for r in revs] == ["FAIL", "PASS"]

    apply_r = client.post(f"/api/jobs/{jid}/revisions/{revs[-1]['id']}/apply")
    assert apply_r.status_code == 200
    assert store.read_artifact(jid, "cv") == SUPPORTED_DRAFT


def test_repeated_fabrication_cannot_self_certify_via_rev1_baseline(client, monkeypatch):
    """A fabrication present in rev 1 must NOT become 'supported' ground truth for a later
    revision repeating it: the gate audits against the master CV, where the claim never existed."""
    _set_api_mode(monkeypatch)
    monkeypatch.setattr(ai, "complete", _fake_complete(FABRICATED_DRAFT))
    jid = _new_job(client)
    _events(client, jid, "tailor")  # rev 1: fabricated
    _events(client, jid, "tailor")  # rev 2: the SAME fabricated draft again

    conn = connect()
    revs = store.list_revisions(conn, jid, "cv")
    assert len(revs) == 2

    apply_r = client.post(f"/api/jobs/{jid}/revisions/{revs[-1]['id']}/apply")
    assert apply_r.status_code == 409
    assert store.read_artifact(jid, "cv") is None
    assert store.get_job(conn, jid)["truth_audit"] != "PASS"


# ---- negative: a FAIL-verdict revision cannot be applied and never promotes job truth_audit --

def test_fail_revision_cannot_be_applied_and_does_not_promote(client, monkeypatch):
    _set_api_mode(monkeypatch)
    monkeypatch.setattr(ai, "complete", _fake_complete(FABRICATED_DRAFT))
    jid = _new_job(client)

    _events(client, jid, "tailor")
    conn = connect()
    rev = store.list_revisions(conn, jid, "cv")[0]
    assert rev["truth_audit"] == "FAIL"
    assert rev["applied"] == 0

    apply_r = client.post(f"/api/jobs/{jid}/revisions/{rev['id']}/apply")
    assert apply_r.status_code == 409

    # revision stays un-applied and disk stays untouched
    assert store.get_revision(conn, rev["id"])["applied"] == 0
    assert store.read_artifact(jid, "cv") is None

    # job-level truth_audit was never promoted
    job = store.get_job(conn, jid)
    assert job["truth_audit"] != "PASS"

    # render still refuses
    render_r = client.post(f"/api/jobs/{jid}/render")
    assert render_r.status_code == 409
