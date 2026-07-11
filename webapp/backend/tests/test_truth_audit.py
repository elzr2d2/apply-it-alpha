"""Unit tests for the fail-closed truth-audit gate (A3). NO real network call, NO real
`anthropic` import -- the `api` strategy is exercised only through a monkeypatched fake
`ai.complete`, mirroring test_ai_service.py."""
import pytest

from app import config
from app.services import truth_audit

MASTER = (
    "## Experience\n"
    "- Backend engineer at Acme Corp, 2019-2023\n"
    "- Built payment service handling 2M requests/day\n"
    "- Used Python, FastAPI, PostgreSQL\n"
)


# ---- mock strategy (delegates to pipeline.audit_reorder) -------------------

def test_mock_strategy_pass_on_subset_reorder():
    draft = "- Used Python, FastAPI, PostgreSQL\n- Backend engineer at Acme Corp, 2019-2023\n"
    assert truth_audit.verdict(MASTER, draft, "cv", "mock") == "PASS"


def test_mock_strategy_fail_on_fabricated_line():
    draft = MASTER + "\n- Rust skill (invented, not in master)\n"
    assert truth_audit.verdict(MASTER, draft, "cv", "mock") == "FAIL"


# ---- deterministic strategy (cli mode) -------------------------------------

def test_deterministic_strategy_pass_when_claims_supported():
    draft = "- Backend engineer at Acme Corp, 2019-2023\n- Used Python, FastAPI, PostgreSQL\n"
    assert truth_audit.verdict(MASTER, draft, "cv", "cli") == "PASS"


def test_deterministic_strategy_fail_on_fabricated_claim():
    draft = (
        "- Backend engineer at Acme Corp, 2019-2023\n"
        "- Led a team of 40 engineers at Globex Megacorp\n"  # fabricated employer/metric
    )
    assert truth_audit.verdict(MASTER, draft, "cv", "cli") == "FAIL"


def test_deterministic_strategy_fail_on_blank_draft():
    assert truth_audit.verdict(MASTER, "   \n\n", "cv", "cli") == "FAIL"
    assert truth_audit.verdict(MASTER, "", "cv", "cli") == "FAIL"


# ---- api strategy (monkeypatched ai.complete -- never a live call) --------

def test_api_strategy_pass_when_fake_model_says_pass(monkeypatch):
    monkeypatch.setattr(truth_audit.ai, "complete", lambda *a, **k: "PASS")
    draft = "- Used Python, FastAPI, PostgreSQL\n"
    assert truth_audit.verdict(MASTER, draft, "cv", "api") == "PASS"


def test_api_strategy_fail_when_fake_model_says_fail(monkeypatch):
    monkeypatch.setattr(truth_audit.ai, "complete", lambda *a, **k: "FAIL")
    draft = "- Led a team of 40 engineers at Globex Megacorp\n"
    assert truth_audit.verdict(MASTER, draft, "cv", "api") == "FAIL"


def test_api_strategy_fails_closed_on_ai_error(monkeypatch):
    """ai.complete raising (e.g. missing key) must resolve to FAIL, never PASS."""
    def _raise(*a, **k):
        raise truth_audit.ai.AiError("ANTHROPIC_API_KEY is not set")

    monkeypatch.setattr(truth_audit.ai, "complete", _raise)
    assert truth_audit.verdict(MASTER, "- Used Python, FastAPI, PostgreSQL\n", "cv", "api") == "FAIL"


def test_api_strategy_fails_closed_on_unexpected_exception(monkeypatch):
    def _raise(*a, **k):
        raise RuntimeError("network timeout")

    monkeypatch.setattr(truth_audit.ai, "complete", _raise)
    assert truth_audit.verdict(MASTER, "- Used Python, FastAPI, PostgreSQL\n", "cv", "api") == "FAIL"


def test_api_strategy_fails_closed_on_unparseable_model_response(monkeypatch):
    monkeypatch.setattr(truth_audit.ai, "complete", lambda *a, **k: "maybe?")
    assert truth_audit.verdict(MASTER, "- Used Python, FastAPI, PostgreSQL\n", "cv", "api") == "FAIL"


def test_api_strategy_fails_closed_on_blank_draft(monkeypatch):
    monkeypatch.setattr(truth_audit.ai, "complete", lambda *a, **k: "PASS")
    assert truth_audit.verdict(MASTER, "   ", "cv", "api") == "FAIL"


def test_api_strategy_never_installs_tools(monkeypatch):
    """The rubric call must stay text-only: no `tools=` kwarg is ever passed to ai.complete."""
    captured = {}

    def _fake_complete(prompt, *, system=None, max_tokens=1024, usage_sink=None, model=None):
        captured["system"] = system
        captured["prompt"] = prompt
        return "PASS"

    monkeypatch.setattr(truth_audit.ai, "complete", _fake_complete)
    truth_audit.verdict(MASTER, "- Used Python, FastAPI, PostgreSQL\n", "cv", "api")
    assert "system" in captured and captured["system"]
    # MASTER now travels in the cacheable system blocks, not the user prompt (item 6).
    assert any(MASTER in block["text"] for block in captured["system"])


# ---- per-stage audit model override (token-waste roadmap item 5) ----------

def test_api_verdict_uses_audit_model(monkeypatch):
    """The audit call must pass config.anthropic_audit_model() through to ai.complete."""
    monkeypatch.setenv("APPLYIT_AUDIT_MODEL", "cheap-audit-model")
    captured = {}

    def fake_complete(prompt, *, system=None, max_tokens=0, usage_sink=None, model=None):
        captured["model"] = model
        return "PASS"

    monkeypatch.setattr(truth_audit.ai, "complete", fake_complete)
    assert truth_audit._api_verdict("master facts", "- master facts", "cv") == "PASS"
    assert captured["model"] == "cheap-audit-model"


def test_audit_model_defaults_to_main_model(monkeypatch):
    monkeypatch.delenv("APPLYIT_AUDIT_MODEL", raising=False)
    monkeypatch.setenv("APPLYIT_AI_MODEL", "main-model")
    assert config.anthropic_audit_model() == "main-model"


# ---- prompt-cache the audit's static prefix (token-waste roadmap item 6) --

def test_api_verdict_caches_master_prefix(monkeypatch):
    """Rubric + master CV go in system blocks; the LAST block carries cache_control ephemeral;
    the user prompt contains the draft but NOT the master CV."""
    captured = {}

    def fake_complete(prompt, *, system=None, max_tokens=0, usage_sink=None, model=None):
        captured["prompt"], captured["system"] = prompt, system
        return "PASS"

    monkeypatch.setattr(truth_audit.ai, "complete", fake_complete)
    truth_audit._api_verdict("UNIQUE-MASTER-LINE", "- UNIQUE-MASTER-LINE", "cv")

    system = captured["system"]
    assert isinstance(system, list) and len(system) == 2
    assert system[0]["text"] == truth_audit._RUBRIC_SYSTEM
    assert "UNIQUE-MASTER-LINE" in system[1]["text"]
    assert system[1]["cache_control"] == {"type": "ephemeral"}
    assert "UNIQUE-MASTER-LINE" in captured["prompt"]          # the draft itself
    assert "MASTER CV" not in captured["prompt"]                # master no longer in user msg


# ---- api strategy two-tier fast-FAIL pre-gate (token-waste roadmap item 4) -

def _boom_counter(monkeypatch):
    """Monkeypatch ai.complete to a callable that counts calls and raises if ever invoked."""
    calls = {"n": 0}

    def _fake(*a, **k):
        calls["n"] += 1
        raise AssertionError("ai.complete should not be called when the deterministic pre-gate fails")

    monkeypatch.setattr(truth_audit.ai, "complete", _fake)
    return calls


def test_api_pregate_fast_fails_unsupported_draft_without_model_call(monkeypatch):
    calls = _boom_counter(monkeypatch)
    draft = "- Led a team of 40 engineers at Globex Megacorp\n"  # fabricated, unsupported
    assert truth_audit.verdict(MASTER, draft, "cv", "api") == "FAIL"
    assert calls["n"] == 0


def test_api_pregate_blank_draft_skips_model_call(monkeypatch):
    calls = _boom_counter(monkeypatch)
    assert truth_audit.verdict(MASTER, "   \n\n", "cv", "api") == "FAIL"
    assert calls["n"] == 0


def test_api_pregate_deterministic_pass_does_not_shortcut_model_governs(monkeypatch):
    calls = {"n": 0}

    def _fake(*a, **k):
        calls["n"] += 1
        return "FAIL"

    monkeypatch.setattr(truth_audit.ai, "complete", _fake)
    draft = "- Used Python, FastAPI, PostgreSQL\n"  # supported by MASTER
    assert truth_audit.verdict(MASTER, draft, "cv", "api") == "FAIL"
    assert calls["n"] == 1


def test_api_pregate_supported_draft_reaches_model_pass(monkeypatch):
    calls = {"n": 0}

    def _fake(*a, **k):
        calls["n"] += 1
        return "PASS"

    monkeypatch.setattr(truth_audit.ai, "complete", _fake)
    draft = "- Used Python, FastAPI, PostgreSQL\n"  # supported by MASTER
    assert truth_audit.verdict(MASTER, draft, "cv", "api") == "PASS"
    assert calls["n"] == 1


# ---- unknown mode / config errors always fail closed -----------------------

def test_unknown_mode_fails_closed():
    assert truth_audit.verdict(MASTER, "- Used Python", "cv", "not-a-real-mode") == "FAIL"


def test_verdict_never_raises_even_on_garbage_inputs():
    # None-like/garbage master shouldn't blow up the gate; must resolve to a verdict, not raise.
    result = truth_audit.verdict(None, None, "cv", "mock")  # type: ignore[arg-type]
    assert result in ("PASS", "FAIL")


# ---- verdict_for_current_mode reads config.ai_mode() -----------------------

def test_verdict_for_current_mode_defaults_to_mock(monkeypatch):
    monkeypatch.delenv("APPLYIT_AI_MODE", raising=False)
    draft = "- Used Python, FastAPI, PostgreSQL\n"
    assert truth_audit.verdict_for_current_mode(MASTER, draft, "cv") == "PASS"


# ---- shared claim function used by review.py --------------------------------

def test_evaluate_claims_matches_review_claim_shape():
    draft = "- Used Python, FastAPI, PostgreSQL\n- Led a team of 40 at Globex Megacorp\n"
    claims = truth_audit.evaluate_claims(draft, MASTER)
    assert claims, "expected at least one claim"
    assert {"claim_text", "master_cv_lines", "verdict"} <= set(claims[0].keys())
    verdicts = {c["verdict"] for c in claims}
    assert "supported" in verdicts and "unsupported" in verdicts
