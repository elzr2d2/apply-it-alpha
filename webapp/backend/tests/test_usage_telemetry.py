"""Unit + integration tests for API-usage telemetry (S3).

NO real network call, NO real `anthropic` import -- mirrors test_ai_service.py's fake-module
pattern. Telemetry writes to a tmp path (or `path=` override) in every test, never the real
`memory/agent_usage.jsonl`.
"""
import json
import sys
import types

import pytest

from app.services import ai, usage_telemetry


@pytest.fixture(autouse=True)
def _reset_ai_client_cache():
    """Every test here installs its own fake `anthropic` module; without this, a client cached
    from an earlier test (Task 5's `_get_client`) could leak into a later test."""
    ai._reset_client_cache()
    yield
    ai._reset_client_cache()


# ---- (a)/(b) record() unit tests --------------------------------------------

def test_record_writes_one_line_with_required_keys_and_omits_absent_optionals(tmp_path):
    path = tmp_path / "usage.jsonl"
    metrics = {
        "model": "claude-opus-4-8",
        "input_tokens": 10,
        "output_tokens": 20,
        "latency_ms": 123,
        "stop_reason": "end_turn",
    }
    usage_telemetry.record("cv", metrics, path=path)

    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    event = json.loads(lines[0])
    for key in ("ts", "stage", "model", "input_tokens", "output_tokens", "latency_ms", "stop_reason"):
        assert key in event
    assert event["stage"] == "cv"
    assert event["model"] == "claude-opus-4-8"
    assert "cache_creation_tokens" not in event
    assert "cache_read_tokens" not in event
    assert "pass" not in event


def test_record_includes_cache_and_pass_keys_when_present(tmp_path):
    path = tmp_path / "usage.jsonl"
    metrics = {
        "model": "claude-opus-4-8",
        "input_tokens": 10,
        "output_tokens": 20,
        "cache_creation_tokens": 5,
        "cache_read_tokens": 3,
        "latency_ms": 50,
        "stop_reason": "end_turn",
    }
    usage_telemetry.record("truth_audit", metrics, passed=True, path=path)

    event = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
    assert event["cache_creation_tokens"] == 5
    assert event["cache_read_tokens"] == 3
    assert event["pass"] is True


def test_record_never_raises_on_bad_path(tmp_path):
    # A file (not a directory) as the parent of the target path makes mkdir fail.
    bogus_parent = tmp_path / "not_a_dir"
    bogus_parent.write_text("x", encoding="utf-8")
    bad_path = bogus_parent / "sub" / "usage.jsonl"

    usage_telemetry.record("cv", {"model": "m"}, path=bad_path)  # must not raise


# ---- (c) ai.complete invokes the sink correctly -----------------------------

class _FakeUsage:
    def __init__(self, input_tokens=7, output_tokens=13):
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        # No cache_creation_input_tokens / cache_read_input_tokens attributes -- getattr falls
        # back to None for those, mirroring a plain non-caching response.


class _FakeBlock:
    def __init__(self, text: str) -> None:
        self.type = "text"
        self.text = text


class _FakeResponse:
    def __init__(self, text: str, stop_reason: str = "end_turn") -> None:
        self.content = [_FakeBlock(text)]
        self.stop_reason = stop_reason
        self.model = "claude-opus-4-8"
        self.usage = _FakeUsage()


def _install_fake_anthropic(monkeypatch, response: _FakeResponse) -> list:
    calls: list = []

    class _FakeMessages:
        def create(self, **kwargs):
            calls.append(kwargs)
            return response

    class _FakeAnthropic:
        def __init__(self, **kwargs):
            self.api_key = kwargs.get("api_key")
            self.messages = _FakeMessages()

    fake_module = types.ModuleType("anthropic")
    fake_module.Anthropic = _FakeAnthropic
    monkeypatch.setitem(sys.modules, "anthropic", fake_module)
    return calls


def test_ai_complete_invokes_usage_sink_with_expected_metrics(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-test-key")
    calls = _install_fake_anthropic(monkeypatch, _FakeResponse("hello world"))

    sink_metrics = {}
    result = ai.complete("say hi", usage_sink=sink_metrics.update)

    assert result == "hello world"
    assert "tools" not in calls[0]
    assert sink_metrics["model"] == "claude-opus-4-8"
    assert sink_metrics["input_tokens"] == 7
    assert sink_metrics["output_tokens"] == 13
    assert sink_metrics["stop_reason"] == "end_turn"
    assert sink_metrics["cache_creation_tokens"] is None
    assert sink_metrics["cache_read_tokens"] is None
    assert isinstance(sink_metrics["latency_ms"], int)
    assert sink_metrics["latency_ms"] >= 0


def test_ai_complete_without_sink_is_unaffected(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-test-key")
    _install_fake_anthropic(monkeypatch, _FakeResponse("hello world"))

    assert ai.complete("say hi") == "hello world"


# ---- (d) integration: api-mode tailor run writes two events ----------------

from app.db import connect  # noqa: E402
from app.services import pipeline, store, truth_audit  # noqa: E402

SUPPORTED_DRAFT = (
    "## PROFESSIONAL EXPERIENCE\n\n"
    "- AI Automation Engineer at NimbusWorks, building agentic AI workflows.\n"
)


def _fake_complete_for_pipeline(draft_text: str):
    def _fake(prompt, *, system=None, max_tokens=1024, usage_sink=None, model=None):
        response = _FakeResponse("PASS" if "Verdict (PASS or FAIL only)" in prompt else draft_text)
        if usage_sink is not None:
            usage_sink({
                "model": response.model,
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens,
                "cache_creation_tokens": None,
                "cache_read_tokens": None,
                "stop_reason": response.stop_reason,
                "latency_ms": 1,
            })
        return "PASS" if "Verdict (PASS or FAIL only)" in prompt else draft_text
    return _fake


def _set_api_mode(monkeypatch) -> None:
    monkeypatch.setenv("APPLYIT_AI_MODE", "api")
    monkeypatch.setattr(pipeline, "MODE", "api")
    monkeypatch.setattr(pipeline, "LIVE", True)


def _new_job(client) -> str:
    r = client.post("/api/jobs", json={
        "company": "Acme Test Co", "role": "Widget Engineer",
        "jd_text": "Widget Engineer role. Build agentic automation and lifecycle hooks.",
    })
    assert r.status_code == 200
    return r.json()["job_id"]


def _run_stage(client, job_id: str, stage: str) -> None:
    r = client.post(f"/api/jobs/{job_id}/run/{stage}")
    assert r.status_code == 200


def test_api_mode_tailor_run_writes_two_telemetry_events(client, monkeypatch, tmp_path):
    usage_path = tmp_path / "agent_usage.jsonl"
    monkeypatch.setenv("APPLYIT_USAGE_LOG", str(usage_path))
    _set_api_mode(monkeypatch)
    monkeypatch.setattr(ai, "complete", _fake_complete_for_pipeline(SUPPORTED_DRAFT))
    jid = _new_job(client)

    _run_stage(client, jid, "tailor")

    lines = usage_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    events = [json.loads(ln) for ln in lines]

    cv_events = [e for e in events if e["stage"] == "cv"]
    audit_events = [e for e in events if e["stage"] == "truth_audit"]
    assert len(cv_events) == 1
    assert len(audit_events) == 1
    assert "pass" not in cv_events[0]
    assert isinstance(audit_events[0]["pass"], bool)


# ---- (e) mock-mode writes zero telemetry lines ------------------------------

def test_mock_mode_tailor_run_writes_no_telemetry(client, tmp_path, monkeypatch):
    usage_path = tmp_path / "agent_usage.jsonl"
    monkeypatch.setenv("APPLYIT_USAGE_LOG", str(usage_path))

    jobs = client.get("/api/jobs").json()
    jid = next(j["id"] for j in jobs if j["company"] == "Globex")
    _run_stage(client, jid, "tailor")

    assert not usage_path.exists()


# ---- (f) telemetry write failure never breaks a supported draft's audit ----

def test_telemetry_write_failure_does_not_break_audit(client, monkeypatch, tmp_path):
    usage_path = tmp_path / "agent_usage.jsonl"
    monkeypatch.setenv("APPLYIT_USAGE_LOG", str(usage_path))
    _set_api_mode(monkeypatch)
    monkeypatch.setattr(ai, "complete", _fake_complete_for_pipeline(SUPPORTED_DRAFT))

    from pathlib import Path
    real_open = Path.open

    def _selective_boom(self, *a, **k):
        if self == usage_path:
            raise OSError("disk full")
        return real_open(self, *a, **k)

    monkeypatch.setattr(Path, "open", _selective_boom)

    jid = _new_job(client)
    r = client.post(f"/api/jobs/{jid}/run/tailor")
    assert r.status_code == 200

    conn = connect()
    revs = store.list_revisions(conn, jid, "cv")
    assert len(revs) == 1
    assert revs[0]["truth_audit"] == "PASS"
