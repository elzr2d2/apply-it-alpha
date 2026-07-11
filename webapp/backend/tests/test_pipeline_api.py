"""A4: wiring real api-mode generation into `pipeline.run_stage_events`.

NO network call, NO real `anthropic` import anywhere in this suite — `ai.complete` is
monkeypatched at its source (`app.services.ai.complete`), so every caller that does
`ai.complete(...)` (both `pipeline._api_generate_stage`'s drafting call AND
`truth_audit._api_verdict`'s independent judge call) picks up the same fake. This mirrors
`test_ai_service.py` / `test_truth_audit.py`: mock-mode tests stay untouched and green, and this
file never sets `APPLYIT_AI_MODE=api` outside an individual test's monkeypatch scope.
"""
from app.db import connect
from app.services import ai, pipeline, store, truth_audit

# A marker string that cannot appear in the demo master CV (demo/profile/cv_master.example.md) --
# used to tell a fabricated draft from a supported one without hardcoding call order.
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
    """One fake serves both api-mode calls a generation stage makes: the drafting call (returns
    `draft_text`) and the SEPARATE truth-audit judge call `verdict_for_current_mode` issues right
    after (`truth_audit._build_prompt` always ends with "Verdict (PASS or FAIL only):" — the only
    reliable way to tell the two calls apart without assuming call order)."""
    def _fake(prompt, *, system=None, max_tokens=1024, usage_sink=None, model=None):
        if "Verdict (PASS or FAIL only)" in prompt:
            return "FAIL" if FABRICATED_MARKER in prompt else "PASS"
        return draft_text
    return _fake


def _raising_complete(*a, **k):
    raise ai.AiError("ANTHROPIC_API_KEY is not set; cannot make a live Anthropic API call.")


def _set_api_mode(monkeypatch) -> None:
    """Flip the pipeline to api mode for exactly this test; monkeypatch restores both attributes
    automatically at teardown so no test can leak api mode into another."""
    monkeypatch.setenv("APPLYIT_AI_MODE", "api")  # truth_audit.verdict_for_current_mode reads this
    monkeypatch.setattr(pipeline, "MODE", "api")
    monkeypatch.setattr(pipeline, "LIVE", True)


def _new_job(client) -> str:
    """A fresh job scaffolded through the real intake endpoint -- NOT a pre-seeded demo job, so
    its truth_audit starts unset (None), never PASS, before any api-mode run."""
    r = client.post("/api/jobs", json={
        "company": "Acme Test Co", "role": "Widget Engineer",
        "jd_text": "Widget Engineer role. Build agentic automation and lifecycle hooks.",
    })
    assert r.status_code == 200
    return r.json()["job_id"]


def _events(client, job_id: str, stage: str) -> list[dict]:
    """POST /run/{stage} and parse the SSE body into a list of {step, agent, status, message}."""
    import json as _json
    r = client.post(f"/api/jobs/{job_id}/run/{stage}")
    assert r.status_code == 200
    events = []
    for block in r.text.split("\n\n"):
        for line in block.splitlines():
            if line.startswith("data: "):
                events.append(_json.loads(line[len("data: "):]))
    return events


# ---- 1. fabricated draft: FAIL, never applied, apply/render both refuse -----

def test_fabricated_draft_fails_audit_and_stays_gated(client, monkeypatch):
    _set_api_mode(monkeypatch)
    monkeypatch.setattr(ai, "complete", _fake_complete(FABRICATED_DRAFT))
    jid = _new_job(client)

    events = _events(client, jid, "tailor")
    assert any(e["status"] == "done" and "FAIL" in e["message"] for e in events)

    conn = connect()
    revs = store.list_revisions(conn, jid, "cv")
    assert len(revs) == 1
    rev = revs[0]
    assert rev["applied"] == 0
    assert rev["truth_audit"] == "FAIL"

    apply_r = client.post(f"/api/jobs/{jid}/revisions/{rev['id']}/apply")
    assert apply_r.status_code == 409

    render_r = client.post(f"/api/jobs/{jid}/render")
    assert render_r.status_code == 409

    # disk stays untouched -- the pipeline never writes an artifact
    assert store.read_artifact(jid, "cv") is None


# ---- 1b. two-tier audit (token-waste roadmap item 4): fast-FAIL pre-gate skips the live call --

def test_fabricated_draft_skips_audit_model_call(client, monkeypatch):
    """A deterministically-unsupported draft is fast-FAILed by the Tier-1 pre-gate in
    `truth_audit._api_verdict_two_tier` -- the live audit model call (Tier 2) is never reached.
    Proven by capturing every prompt `ai.complete` receives: exactly one drafting prompt, zero
    audit prompts (no "Verdict (PASS or FAIL only)" prompt at all)."""
    _set_api_mode(monkeypatch)
    prompts: list[str] = []

    def _capturing_complete(prompt, *, system=None, max_tokens=1024, usage_sink=None, model=None):
        prompts.append(prompt)
        if "Verdict (PASS or FAIL only)" in prompt:
            return "FAIL" if FABRICATED_MARKER in prompt else "PASS"
        return FABRICATED_DRAFT

    monkeypatch.setattr(ai, "complete", _capturing_complete)
    jid = _new_job(client)

    events = _events(client, jid, "tailor")
    assert any(e["status"] == "done" and "FAIL" in e["message"] for e in events)

    draft_prompts = [p for p in prompts if "Verdict (PASS or FAIL only)" not in p]
    audit_prompts = [p for p in prompts if "Verdict (PASS or FAIL only)" in p]
    assert len(draft_prompts) == 1   # the generation call happened
    assert len(audit_prompts) == 0   # proof: the live audit call was skipped entirely

    conn = connect()
    revs = store.list_revisions(conn, jid, "cv")
    assert len(revs) == 1
    rev = revs[0]
    assert rev["applied"] == 0
    assert rev["truth_audit"] == "FAIL"

    apply_r = client.post(f"/api/jobs/{jid}/revisions/{rev['id']}/apply")
    assert apply_r.status_code == 409

    render_r = client.post(f"/api/jobs/{jid}/render")
    assert render_r.status_code == 409

    assert store.read_artifact(jid, "cv") is None


def test_supported_draft_still_reaches_audit_model(client, monkeypatch):
    """A deterministically-supported draft is NEVER fast-PASSed: Tier 1's PASS is discarded and
    Tier 2's live audit model call still runs. Proven by capturing every prompt: exactly one
    drafting prompt AND exactly one audit prompt, verdict PASS."""
    _set_api_mode(monkeypatch)
    prompts: list[str] = []

    def _capturing_complete(prompt, *, system=None, max_tokens=1024, usage_sink=None, model=None):
        prompts.append(prompt)
        if "Verdict (PASS or FAIL only)" in prompt:
            return "PASS"
        return SUPPORTED_DRAFT

    monkeypatch.setattr(ai, "complete", _capturing_complete)
    jid = _new_job(client)

    events = _events(client, jid, "tailor")
    assert any(e["status"] == "done" and "PASS" in e["message"] for e in events)

    draft_prompts = [p for p in prompts if "Verdict (PASS or FAIL only)" not in p]
    audit_prompts = [p for p in prompts if "Verdict (PASS or FAIL only)" in p]
    assert len(draft_prompts) == 1   # the generation call happened
    assert len(audit_prompts) == 1   # proof: the live audit call still ran -- never a fast-PASS

    conn = connect()
    revs = store.list_revisions(conn, jid, "cv")
    assert len(revs) == 1
    assert revs[0]["truth_audit"] == "PASS"


# ---- 2. supported draft: PASS, but still proposed-only (no auto-apply) -----

def test_supported_draft_passes_audit_but_is_not_auto_applied(client, monkeypatch):
    _set_api_mode(monkeypatch)
    monkeypatch.setattr(ai, "complete", _fake_complete(SUPPORTED_DRAFT))
    jid = _new_job(client)

    events = _events(client, jid, "tailor")
    assert any(e["status"] == "done" and "PASS" in e["message"] for e in events)

    conn = connect()
    revs = store.list_revisions(conn, jid, "cv")
    assert len(revs) == 1
    rev = revs[0]
    assert rev["truth_audit"] == "PASS"
    assert rev["applied"] == 0        # proposed only -- human Apply is a separate step

    # render still refuses: this job's own truth_audit field was never flipped to PASS by the
    # pipeline (only a human Apply establishes a render-eligible PASS) -- see A4 decision notes.
    render_r = client.post(f"/api/jobs/{jid}/render")
    assert render_r.status_code == 409
    assert store.read_artifact(jid, "cv") is None


# ---- 3. generation error: failed event, no revision, no PASS artifact ------

def test_generation_error_yields_failed_event_and_creates_no_revision(client, monkeypatch):
    _set_api_mode(monkeypatch)
    monkeypatch.setattr(ai, "complete", _raising_complete)
    jid = _new_job(client)

    events = _events(client, jid, "tailor")
    assert events, "expected at least one event"
    assert events[-1]["status"] == "failed"

    conn = connect()
    assert store.list_revisions(conn, jid, "cv") == []
    assert store.read_artifact(jid, "cv") is None


def test_truncated_generation_fails_closed_but_records_spend(client, monkeypatch, tmp_path):
    """S4 live catch #4: stop_reason=max_tokens means a mid-sentence partial draft. ai.complete
    raises AiError for it AFTER feeding the usage sink; the pipeline must yield a failed event,
    store NO revision, and still record the (real, paid-for) usage event."""
    import os

    from app.services import usage_telemetry

    _set_api_mode(monkeypatch)

    def _truncating_complete(prompt, *, system=None, max_tokens=1024, usage_sink=None, model=None):
        if usage_sink is not None:
            usage_sink({"model": "fake", "input_tokens": 3000, "output_tokens": max_tokens,
                        "stop_reason": "max_tokens", "latency_ms": 1})
        raise ai.AiError(
            f"Model output truncated (stop_reason=max_tokens at max_tokens={max_tokens}); "
            "refusing partial content."
        )

    monkeypatch.setattr(ai, "complete", _truncating_complete)
    jid = _new_job(client)

    events = _events(client, jid, "tailor")
    assert events[-1]["status"] == "failed"
    assert "max_tokens" in events[-1]["message"]

    conn = connect()
    assert store.list_revisions(conn, jid, "cv") == []

    log = os.environ["APPLYIT_USAGE_LOG"]
    with open(log, encoding="utf-8") as fh:
        lines = [line for line in fh if '"stage": "cv"' in line]
    assert len(lines) == 1, "the spent-but-failed call must appear in the usage log exactly once"
    assert '"stop_reason": "max_tokens"' in lines[0]


def test_generation_call_passes_headroom_max_tokens(client, monkeypatch):
    """The drafting call must request pipeline.GENERATION_MAX_TOKENS, never ai.complete's
    1024-token default (which truncated real CVs in the S4 live run). The audit judge call keeps
    its own tiny cap — only the drafting call is pinned here."""
    _set_api_mode(monkeypatch)
    seen: list = []
    inner = _fake_complete(SUPPORTED_DRAFT)

    def _capturing_complete(prompt, *, system=None, max_tokens=1024, usage_sink=None, model=None):
        if "Verdict (PASS or FAIL only)" not in prompt:
            seen.append(max_tokens)
        return inner(prompt, system=system, max_tokens=max_tokens, usage_sink=usage_sink)

    monkeypatch.setattr(ai, "complete", _capturing_complete)
    jid = _new_job(client)

    events = _events(client, jid, "tailor")
    assert any(e["status"] == "done" for e in events)
    assert seen == [pipeline.GENERATION_MAX_TOKENS]
    assert pipeline.GENERATION_MAX_TOKENS >= 4096


def test_fence_wrapped_draft_is_unwrapped_before_store_and_audit(client, monkeypatch):
    """S4 live catch #5: sonnet sometimes wraps the whole draft in ```markdown ... ```. The stored
    revision must carry the unwrapped content (fence lines would otherwise flow into the applied
    artifact and the docx/pdf render as literal text)."""
    _set_api_mode(monkeypatch)
    fenced = f"```markdown\n{SUPPORTED_DRAFT.strip()}\n```"
    monkeypatch.setattr(ai, "complete", _fake_complete(fenced))
    jid = _new_job(client)

    events = _events(client, jid, "tailor")
    assert any(e["status"] == "done" for e in events)

    conn = connect()
    revs = store.list_revisions(conn, jid, "cv")
    assert len(revs) == 1
    assert "```" not in revs[0]["content_md"]
    assert "AI Automation Engineer at NimbusWorks" in revs[0]["content_md"]
    assert revs[0]["truth_audit"] == "PASS"


# ---- cover-letter generation stage also wires through -----------------------

def test_cover_letter_stage_generates_and_audits(client, monkeypatch):
    _set_api_mode(monkeypatch)
    monkeypatch.setattr(ai, "complete", _fake_complete(SUPPORTED_DRAFT))
    jid = _new_job(client)

    events = _events(client, jid, "letter")
    assert any(e["agent"] == "cover-letter-writer" and e["status"] == "done" for e in events)

    conn = connect()
    revs = store.list_revisions(conn, jid, "cover_letter")
    assert len(revs) == 1
    assert revs[0]["truth_audit"] == "PASS"
    assert revs[0]["applied"] == 0


# ---- audit stage reports the stored verdict, not a fresh disk/model read ---

def test_audit_stage_reports_latest_stored_verdict(client, monkeypatch):
    _set_api_mode(monkeypatch)
    monkeypatch.setattr(ai, "complete", _fake_complete(FABRICATED_DRAFT))
    jid = _new_job(client)

    _events(client, jid, "tailor")  # generates + stores the FAIL revision
    audit_events = _events(client, jid, "audit")
    assert len(audit_events) == 1
    assert "FAIL" in audit_events[0]["message"]


# ---- analyze stays narration-only: no cv/cover artifact is touched ----

def test_analyze_stage_in_api_mode_creates_no_artifact(client, monkeypatch):
    _set_api_mode(monkeypatch)
    # No draft/verdict call should even be reachable for analyze -- prove it by making any
    # ai.complete call blow up the test outright.
    def _boom(*a, **k):
        raise AssertionError("analyze must not call ai.complete")
    monkeypatch.setattr(ai, "complete", _boom)
    jid = _new_job(client)

    events = _events(client, jid, "analyze")
    assert len(events) == len(pipeline.STAGES)
    assert all(e["status"] == "done" and "[api]" in e["message"] for e in events)

    conn = connect()
    assert store.list_revisions(conn, jid, "cv") == []
    assert store.list_revisions(conn, jid, "cover_letter") == []


# ---- full chains the two real generation stages (S4 catch #2) ---------------

def test_full_stage_chains_tailor_then_letter_propose_only(client, monkeypatch):
    """api-mode `full` produces TWO proposed revisions (one cv, one cover_letter), each carrying
    its own verdict, both applied=0, nothing written to disk, job-level truth_audit never flipped
    (render still 409). SSE frames carry distinct step numbers per stage."""
    _set_api_mode(monkeypatch)
    monkeypatch.setattr(ai, "complete", _fake_complete(SUPPORTED_DRAFT))
    jid = _new_job(client)

    events = _events(client, jid, "full")
    done = [e for e in events if e["status"] == "done"]
    assert [(e["step"], e["agent"]) for e in done] == [
        (1, "cv-tailor"), (2, "cover-letter-writer"),
    ]
    assert all("PASS" in e["message"] for e in done)

    conn = connect()
    for kind in ("cv", "cover_letter"):
        revs = store.list_revisions(conn, jid, kind)
        assert len(revs) == 1
        assert revs[0]["truth_audit"] == "PASS"
        assert revs[0]["applied"] == 0
        assert store.read_artifact(jid, kind) is None

    # propose-only: the pipeline never flips the job-level verdict, so render still refuses
    render_r = client.post(f"/api/jobs/{jid}/render")
    assert render_r.status_code == 409


def test_full_stage_tailor_failure_does_not_block_letter(client, monkeypatch):
    """Continue-on-failure (test-pinned per the S4 catch #2 decision): a tailor AiError yields
    its own failed frame, and the letter stage STILL runs and reports its own outcome."""
    _set_api_mode(monkeypatch)
    inner = _fake_complete(SUPPORTED_DRAFT)

    def _cv_fails_letter_succeeds(prompt, *, system=None, max_tokens=1024, usage_sink=None, model=None):
        # `_build_generation_prompt` labels the drafting prompt by kind -- "tailored CV" appears
        # only in the cv drafting prompt, never in the letter or audit prompts.
        if "Verdict (PASS or FAIL only)" not in prompt and "tailored CV" in prompt:
            raise ai.AiError("model refused the CV drafting call")
        return inner(prompt, system=system, max_tokens=max_tokens, usage_sink=usage_sink)

    monkeypatch.setattr(ai, "complete", _cv_fails_letter_succeeds)
    jid = _new_job(client)

    events = _events(client, jid, "full")
    failed = [e for e in events if e["status"] == "failed"]
    done = [e for e in events if e["status"] == "done"]
    assert [(e["step"], e["agent"]) for e in failed] == [(1, "cv-tailor")]
    assert [(e["step"], e["agent"]) for e in done] == [(2, "cover-letter-writer")]

    conn = connect()
    assert store.list_revisions(conn, jid, "cv") == []
    letter_revs = store.list_revisions(conn, jid, "cover_letter")
    assert len(letter_revs) == 1
    assert letter_revs[0]["applied"] == 0
    assert store.read_artifact(jid, "cv") is None
    assert store.read_artifact(jid, "cover_letter") is None


# ---- mock-mode behavior is unchanged by any of the above --------------------

# ---- evidence pack (token-waste roadmap item 3): drafting prompt is shrunk, audit is not -----

# A sentinel content line sharing NO terms with `_new_job`'s JD ("Widget Engineer role. Build
# agentic automation and lifecycle hooks."), plus overlapping lines so the evidence-pack
# preselector genuinely EXCLUDES the sentinel by term-matching rather than falling back to "all
# lines" (the fallback only triggers when selection is entirely empty).
SENTINEL_LINE = "- SENTINEL_UNMATCHED_FACT zzqxfoo"
_LEAK_GUARD_MASTER = (
    "# CV\n\n"
    "## EXPERIENCE\n"
    "- Widget Engineer building agentic automation for lifecycle hooks and systems.\n"
    "- Automated widget lifecycle pipelines using agentic workflows.\n"
    f"{SENTINEL_LINE}\n"
)


def test_evidence_pack_feeds_drafting_prompt_only_not_audit(client, monkeypatch):
    """The drafting prompt gets the shrunk evidence pack (no sentinel leak); the independent
    truth-audit call still gets the FULL master CV (sentinel present) -- proving no leak either
    direction. Since token-waste roadmap item 6, the master CV travels in the audit call's
    cacheable `system` blocks rather than its user prompt, so the sentinel is asserted there."""
    _set_api_mode(monkeypatch)

    from app import config
    (config.profile_dir() / "cv_master.md").write_text(_LEAK_GUARD_MASTER, encoding="utf-8")

    calls: list[tuple] = []

    def _capturing_complete(prompt, *, system=None, max_tokens=1024, usage_sink=None, model=None):
        calls.append((prompt, system))
        if "Verdict (PASS or FAIL only)" in prompt:
            return "PASS"
        return SUPPORTED_DRAFT

    monkeypatch.setattr(ai, "complete", _capturing_complete)
    jid = _new_job(client)

    events = _events(client, jid, "tailor")
    assert any(e["status"] == "done" and "PASS" in e["message"] for e in events)

    draft_calls = [c for c in calls if "Verdict (PASS or FAIL only)" not in c[0]]
    audit_calls = [c for c in calls if "Verdict (PASS or FAIL only)" in c[0]]
    assert len(draft_calls) == 1
    assert len(audit_calls) == 1
    draft_prompt, _draft_system = draft_calls[0]
    audit_prompt, audit_system = audit_calls[0]

    # drafting prompt: evidence-pack framing, at least one item, sentinel excluded
    assert "EVIDENCE PACK" in draft_prompt
    assert "[E1]" in draft_prompt
    assert "SENTINEL_UNMATCHED_FACT" not in draft_prompt

    # audit call: still the FULL master CV, sentinel present -- no leak, no shrinking; it now
    # lives in the cacheable system blocks, and the user prompt carries only the draft.
    assert "SENTINEL_UNMATCHED_FACT" not in audit_prompt
    assert isinstance(audit_system, list)
    assert any("SENTINEL_UNMATCHED_FACT" in block.get("text", "") for block in audit_system)


def test_mock_mode_tailor_stage_unchanged(client):
    jobs = client.get("/api/jobs").json()
    jid = next(j["id"] for j in jobs if j["company"] == "Globex")
    events = _events(client, jid, "tailor")
    assert events == [{
        "step": 1, "agent": "cv-tailor", "status": "done",
        "message": "[mock] seeded CV revision from artifact",
    }]


def test_mock_mode_full_stage_unchanged(client):
    """The api-mode full-chain (S4 catch #2) must not leak into mock mode: mock `full` stays the
    byte-identical four-agent narration and creates no revisions."""
    jobs = client.get("/api/jobs").json()
    jid = next(j["id"] for j in jobs if j["company"] == "Globex")

    conn = connect()
    before = {k: len(store.list_revisions(conn, jid, k)) for k in ("cv", "cover_letter")}

    events = _events(client, jid, "full")
    assert events == [
        {"step": 1, "agent": "job-analyst", "status": "done",
         "message": f"[mock] job-analyst would run for {jid}"},
        {"step": 2, "agent": "cv-tailor", "status": "done",
         "message": f"[mock] cv-tailor would run for {jid}"},
        {"step": 3, "agent": "truth-auditor", "status": "done",
         "message": f"[mock] truth-auditor would run for {jid}"},
        {"step": 4, "agent": "cover-letter-writer", "status": "done",
         "message": f"[mock] cover-letter-writer would run for {jid}"},
    ]
    after = {k: len(store.list_revisions(conn, jid, k)) for k in ("cv", "cover_letter")}
    assert after == before
