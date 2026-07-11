"""capture_episode.py — through its public interface (classify() and main()'s stdin -> exit
code / appended line). Loaded by file path since .claude/hooks/ is not an importable package
(pattern from test_no_autosubmit.py).

This hook is the observable-events slice of decision-memory step 1: it appends one JSON line
per tracker/pipeline-artifact write, in the ONE canonical Episode schema also written by
scripts/episodes.py (LEARNING-LOOP-DEEP-DIVE.md §2.1: ts, stage, input_ref, signal, pass,
detail, run_id). Never blocks, never reads file content."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "capture_episode", Path(__file__).resolve().parent.parent / ".claude" / "hooks" / "capture_episode.py")
capture_episode = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(capture_episode)


def _payload(file_path: str, tool_name: str = "Write") -> dict:
    return {"tool_name": tool_name, "tool_input": {"file_path": file_path}}


# --- classify(): pure unit tests ---

def test_classify_tracker_json_is_stage_ops():
    result = capture_episode.classify(_payload("data/jobs.json"))
    assert result["stage"] == "ops"
    assert result["signal"] == "tracker"
    assert result["pass"] is True
    assert result["input_ref"] == "data/jobs.json"
    assert result["run_id"] == ""
    assert result["detail"] == "jobs.json written"


def test_classify_meta_json_is_stage_ops_with_run_id():
    result = capture_episode.classify(_payload("jobs/2026-07-02__acme__eng/meta.json"))
    assert result["stage"] == "ops"
    assert result["run_id"] == "2026-07-02__acme__eng"
    assert result["detail"] == "meta.json written"


def test_classify_cv_tailored_is_stage_tailor():
    result = capture_episode.classify(_payload("jobs/2026-07-02__acme__eng/cv_tailored.md"))
    assert result["stage"] == "tailor"
    assert result["run_id"] == "2026-07-02__acme__eng"
    assert result["detail"] == "cv_tailored.md written"


def test_classify_analysis_is_stage_analyze():
    result = capture_episode.classify(_payload("jobs/2026-07-02__acme__eng/analysis.md"))
    assert result["stage"] == "analyze"
    assert result["run_id"] == "2026-07-02__acme__eng"


def test_classify_normalizes_windows_backslash_paths():
    result = capture_episode.classify(_payload("jobs\\2026-07-02__acme__eng\\cv_tailored.md"))
    assert result["stage"] == "tailor"
    assert result["run_id"] == "2026-07-02__acme__eng"
    assert result["input_ref"] == "jobs/2026-07-02__acme__eng/cv_tailored.md"


@pytest.mark.parametrize("path", [
    "scripts/status.py",
    "profile/cv_master.md",
    "jobs/2026-07-02__acme__eng/jd.txt",
])
def test_classify_returns_none_for_untracked_paths(path):
    assert capture_episode.classify(_payload(path)) is None


def test_classify_adr_write_is_stage_decision_with_slug_run_id():
    result = capture_episode.classify(_payload("docs/adr/0003-signal-vocab-scope.md"))
    assert result["stage"] == "decision"
    assert result["signal"] == "tracker"
    assert result["pass"] is True
    assert result["input_ref"] == "docs/adr/0003-signal-vocab-scope.md"
    assert result["run_id"] == "signal-vocab-scope"  # correlates with the manual signal=human line
    assert result["detail"] == "0003-signal-vocab-scope.md written"


def test_classify_adr_windows_backslash_path():
    result = capture_episode.classify(_payload("docs\\adr\\0001-decision-memory-is-a-lesson-subtype.md"))
    assert result["stage"] == "decision"
    assert result["run_id"] == "decision-memory-is-a-lesson-subtype"


def test_classify_all_reads_codex_patch_paths():
    payload = {
        "tool_input": {
            "patch": (
                "*** Begin Patch\n"
                "*** Update File: jobs/2026-07-02__acme__eng/meta.json\n"
                "@@\n"
                "*** Update File: docs/adr/0004-routing.md\n"
                "@@\n"
                "*** End Patch\n"
            )
        }
    }

    results = capture_episode.classify_all(payload)

    assert [result["stage"] for result in results] == ["ops", "decision"]
    assert results[0]["run_id"] == "2026-07-02__acme__eng"
    assert results[1]["run_id"] == "routing"


def test_adr_slug_without_leading_number_returns_stem():
    assert capture_episode.adr_slug("template.md") == "template"


# --- main(): end-to-end via stdin, ROOT monkeypatched to tmp_path ---

def _run_main(monkeypatch, tmp_path, stdin_text: str) -> int:
    monkeypatch.setattr(capture_episode, "ROOT", str(tmp_path))
    monkeypatch.setattr(sys, "stdin", type("S", (), {"read": lambda self=None: stdin_text})())
    monkeypatch.setattr(json, "load", lambda f: json.loads(stdin_text))
    with pytest.raises(SystemExit) as e:
        capture_episode.main()
    return e.value.code


def test_main_appends_one_line_for_tracker_write(monkeypatch, tmp_path):
    (tmp_path / "memory").mkdir()
    payload = json.dumps(_payload("data/jobs.json"))

    code = _run_main(monkeypatch, tmp_path, payload)

    assert code == 0
    lines = (tmp_path / "memory" / "episodes.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    record = json.loads(lines[0])
    assert record["stage"] == "ops"
    assert record["signal"] == "tracker"
    assert record["pass"] is True
    assert record["input_ref"] == "data/jobs.json"
    assert record["run_id"] == ""
    assert "ts" in record and record["ts"]


def test_main_run_twice_appends_two_lines(monkeypatch, tmp_path):
    (tmp_path / "memory").mkdir()
    payload = json.dumps(_payload("jobs/2026-07-02__acme__eng/meta.json"))

    _run_main(monkeypatch, tmp_path, payload)
    _run_main(monkeypatch, tmp_path, payload)

    lines = (tmp_path / "memory" / "episodes.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    for line in lines:
        json.loads(line)  # each is valid JSON


def test_main_on_garbage_stdin_exits_zero_and_appends_nothing(monkeypatch, tmp_path):
    (tmp_path / "memory").mkdir()

    code = _run_main(monkeypatch, tmp_path, "not json")

    assert code == 0
    assert not (tmp_path / "memory" / "episodes.jsonl").exists() or \
        (tmp_path / "memory" / "episodes.jsonl").read_text(encoding="utf-8") == ""


def test_main_on_non_capture_write_exits_zero_and_appends_nothing(monkeypatch, tmp_path):
    (tmp_path / "memory").mkdir()
    payload = json.dumps(_payload("scripts/status.py"))

    code = _run_main(monkeypatch, tmp_path, payload)

    assert code == 0
    episodes_file = tmp_path / "memory" / "episodes.jsonl"
    assert not episodes_file.exists() or episodes_file.read_text(encoding="utf-8") == ""
