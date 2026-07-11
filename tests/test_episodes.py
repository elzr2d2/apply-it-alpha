"""capture() — through the public function, no I/O beyond the append. Deterministic: same
inputs (minus the timestamp) always produce the same record shape. This is the learning loop's
capture step (CONTEXT.md: Episode) — raw material only, never itself a rule."""
import json

import pytest

import episodes
from episodes import capture, Episode, VALID_SIGNALS


def test_fail_signal_appends_exactly_one_well_formed_episode_line(sandbox):
    capture(stage="positioning", signal="oracle", passed=False, detail="AI SDLC recall 0/2")

    path = sandbox / "memory" / "episodes.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1

    record = json.loads(lines[0])
    assert record["stage"] == "positioning"
    assert record["signal"] == "oracle"
    assert record["pass"] is False
    assert record["detail"] == "AI SDLC recall 0/2"
    assert "ts" in record and record["ts"]


def test_creates_memory_dir_and_file_when_absent(sandbox):
    assert not (sandbox / "memory").exists()
    capture(stage="tailor", signal="truth-auditor", passed=True)
    assert (sandbox / "memory" / "episodes.jsonl").exists()


def test_multiple_calls_append_without_overwriting(sandbox):
    capture(stage="tailor", signal="truth-auditor", passed=True)
    capture(stage="positioning", signal="oracle", passed=False)

    path = sandbox / "memory" / "episodes.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["stage"] == "tailor"
    assert json.loads(lines[1])["stage"] == "positioning"


def test_invalid_signal_is_rejected(sandbox):
    with pytest.raises(ValueError):
        capture(stage="tailor", signal="vibes", passed=True)


def test_missing_stage_is_rejected(sandbox):
    with pytest.raises(ValueError):
        capture(stage="", signal="oracle", passed=True)


def test_returns_the_episode_it_wrote(sandbox):
    result = capture(stage="discovery", signal="human", passed=True, input_ref="jobs/x/jd.txt", run_id="run-1")
    assert isinstance(result, Episode)
    assert result.stage == "discovery"
    assert result.input_ref == "jobs/x/jd.txt"
    assert result.run_id == "run-1"


def test_all_declared_signals_are_accepted(sandbox):
    for signal in VALID_SIGNALS:
        capture(stage="ops", signal=signal, passed=True)
    path = sandbox / "memory" / "episodes.jsonl"
    assert len(path.read_text(encoding="utf-8").splitlines()) == len(VALID_SIGNALS)
