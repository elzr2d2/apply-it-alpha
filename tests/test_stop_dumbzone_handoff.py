"""stop_dumbzone_handoff.py — through its real public interface (stdin JSON -> stdout JSON + exit).
Loaded by file path since .claude/hooks/ is not an importable package."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "stop_dumbzone_handoff",
    Path(__file__).resolve().parent.parent / ".claude" / "hooks" / "stop_dumbzone_handoff.py")
hook = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hook)


def test_loop_root_lives_outside_dot_claude():
    """Must match agent_loop.LOOP_ROOT and stay out of .claude/ — headless iterations
    cannot write there (harness sensitive-file protection), so the exit contract would
    be unsatisfiable (2026-07-11 paid smoke run)."""
    assert ".claude" not in hook.LOOP_ROOT.parts


def run(monkeypatch, capsys, payload: dict, env: dict | None = None, tokens: int | None = 0):
    """Run hook.main() with a fake stdin payload; return (exit_code, parsed stdout or None)."""
    raw = json.dumps(payload)
    monkeypatch.setattr(sys, "stdin", type("S", (), {"read": lambda self=None: raw})())
    monkeypatch.setattr(hook.json, "load", lambda f: json.loads(raw))
    monkeypatch.setattr(hook, "context_tokens", lambda _path: tokens)
    for k in ("APPLYIT_LOOP_DIR", "APPLYIT_LOOP_ITER", "APPLYIT_AUTO_LOOP"):
        monkeypatch.delenv(k, raising=False)
    for k, v in (env or {}).items():
        monkeypatch.setenv(k, v)
    with pytest.raises(SystemExit) as e:
        hook.main()
    out = capsys.readouterr().out.strip()
    return e.value.code, (json.loads(out) if out else None)


def write_status(run_dir: Path, state: str, iteration: int, reason: str = "r"):
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "status.json").write_text(
        json.dumps({"state": state, "iteration": iteration, "reason": reason}), encoding="utf-8")


# --- headless mode: contract fulfilled -> allow stop ---

@pytest.mark.parametrize("state", ["done", "blocked"])
def test_headless_allows_when_status_matches_iteration(monkeypatch, capsys, tmp_path, state):
    run_dir = tmp_path / "run"
    write_status(run_dir, state, 3)
    code, out = run(monkeypatch, capsys, {"transcript_path": "t"},
                    env={"APPLYIT_LOOP_DIR": str(run_dir), "APPLYIT_LOOP_ITER": "3"})
    assert code == 0
    assert out is None or "decision" not in out


def test_headless_continue_requires_handoff(monkeypatch, capsys, tmp_path):
    run_dir = tmp_path / "run"
    write_status(run_dir, "continue", 3)  # no handoff.md
    code, out = run(monkeypatch, capsys, {"transcript_path": "t"},
                    env={"APPLYIT_LOOP_DIR": str(run_dir), "APPLYIT_LOOP_ITER": "3"})
    assert code == 0 and out["decision"] == "block" and "handoff" in out["reason"].lower()


def test_headless_continue_with_handoff_allows(monkeypatch, capsys, tmp_path):
    run_dir = tmp_path / "run"
    write_status(run_dir, "continue", 3)
    (run_dir / "handoff.md").write_text("# handoff", encoding="utf-8")
    code, out = run(monkeypatch, capsys, {"transcript_path": "t"},
                    env={"APPLYIT_LOOP_DIR": str(run_dir), "APPLYIT_LOOP_ITER": "3"})
    assert code == 0 and (out is None or "decision" not in out)


# --- headless mode: contract NOT fulfilled ---

def test_headless_dumbzone_blocks_with_handoff_instruction(monkeypatch, capsys, tmp_path):
    run_dir = tmp_path / "run"; run_dir.mkdir()
    code, out = run(monkeypatch, capsys, {"transcript_path": "t"},
                    env={"APPLYIT_LOOP_DIR": str(run_dir), "APPLYIT_LOOP_ITER": "2"},
                    tokens=130_000)
    assert out["decision"] == "block"
    assert "handoff.md" in out["reason"] and '"iteration": 2' in out["reason"]


def test_headless_early_stop_blocks_asking_done_or_blocked(monkeypatch, capsys, tmp_path):
    run_dir = tmp_path / "run"; run_dir.mkdir()
    code, out = run(monkeypatch, capsys, {"transcript_path": "t"},
                    env={"APPLYIT_LOOP_DIR": str(run_dir), "APPLYIT_LOOP_ITER": "2"},
                    tokens=10_000)
    assert out["decision"] == "block"
    assert "state=done" in out["reason"] and "state=blocked" in out["reason"]


def test_headless_stale_iteration_status_is_ignored(monkeypatch, capsys, tmp_path):
    run_dir = tmp_path / "run"
    write_status(run_dir, "done", 1)  # stale: seeded by a previous iteration
    code, out = run(monkeypatch, capsys, {"transcript_path": "t"},
                    env={"APPLYIT_LOOP_DIR": str(run_dir), "APPLYIT_LOOP_ITER": "2"},
                    tokens=10_000)
    assert out["decision"] == "block"


def test_headless_stop_hook_active_failsafe_allows(monkeypatch, capsys, tmp_path):
    run_dir = tmp_path / "run"; run_dir.mkdir()
    code, out = run(monkeypatch, capsys,
                    {"transcript_path": "t", "stop_hook_active": True},
                    env={"APPLYIT_LOOP_DIR": str(run_dir), "APPLYIT_LOOP_ITER": "2"},
                    tokens=130_000)
    assert code == 0 and (out is None or "decision" not in out)


# --- interactive mode (no APPLYIT_LOOP_DIR) ---

def test_interactive_below_threshold_allows_silently(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(hook, "LOOP_ROOT", tmp_path / "loop-runs")
    code, out = run(monkeypatch, capsys, {"transcript_path": "t", "session_id": "s1"},
                    tokens=50_000)
    assert code == 0 and out is None


def test_interactive_unmeasurable_tokens_allows(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(hook, "LOOP_ROOT", tmp_path / "loop-runs")
    code, out = run(monkeypatch, capsys, {"transcript_path": "t", "session_id": "s1"},
                    tokens=None)
    assert code == 0 and out is None


def test_interactive_dumbzone_autoloop_disabled_warns_only(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(hook, "LOOP_ROOT", tmp_path / "loop-runs")
    code, out = run(monkeypatch, capsys, {"transcript_path": "t", "session_id": "s1"},
                    tokens=130_000)
    assert code == 0
    assert "decision" not in (out or {})
    assert "dumbzone" in (out or {}).get("systemMessage", "").lower()


# --- interactive trigger (auto-loop enabled) ---

def _enable(tmp_path, monkeypatch):
    loop_root = tmp_path / "loop-runs"
    loop_root.mkdir(parents=True, exist_ok=True)
    (loop_root / "AUTOLOOP_ENABLED").touch()
    monkeypatch.setattr(hook, "LOOP_ROOT", loop_root)
    return loop_root


def test_interactive_trigger_first_stop_creates_pending_and_blocks(monkeypatch, capsys, tmp_path):
    loop_root = _enable(tmp_path, monkeypatch)
    code, out = run(monkeypatch, capsys, {"transcript_path": "t", "session_id": "s1"},
                    tokens=130_000)
    assert out["decision"] == "block" and "handoff.md" in out["reason"]
    pending = loop_root / ".pending-s1"
    assert pending.exists()
    assert (loop_root / pending.read_text(encoding="utf-8").strip()).is_dir()


def test_interactive_trigger_second_stop_spawns_and_allows(monkeypatch, capsys, tmp_path):
    loop_root = _enable(tmp_path, monkeypatch)
    run_dir = loop_root / "auto-x"; run_dir.mkdir()
    (loop_root / ".pending-s1").write_text("auto-x", encoding="utf-8")
    write_status(run_dir, "continue", 0)
    (run_dir / "handoff.md").write_text("# handoff", encoding="utf-8")
    spawned = []
    monkeypatch.setattr(hook, "spawn_wrapper", lambda rd: spawned.append(rd))
    code, out = run(monkeypatch, capsys, {"transcript_path": "t", "session_id": "s1"},
                    tokens=130_000)
    assert spawned == [run_dir]
    assert code == 0 and "decision" not in out
    assert "retire" in out["systemMessage"].lower() or "auto-x" in out["systemMessage"]
    assert not (loop_root / ".pending-s1").exists()


def test_interactive_trigger_handoff_missing_reblocks_then_failsafe(monkeypatch, capsys, tmp_path):
    loop_root = _enable(tmp_path, monkeypatch)
    run_dir = loop_root / "auto-x"; run_dir.mkdir()
    (loop_root / ".pending-s1").write_text("auto-x", encoding="utf-8")
    monkeypatch.setattr(hook, "spawn_wrapper", lambda rd: (_ for _ in ()).throw(AssertionError))
    code, out = run(monkeypatch, capsys, {"transcript_path": "t", "session_id": "s1"},
                    tokens=130_000)
    assert out["decision"] == "block"
    code, out = run(monkeypatch, capsys,
                    {"transcript_path": "t", "session_id": "s1", "stop_hook_active": True},
                    tokens=130_000)
    assert code == 0 and "decision" not in (out or {})


def test_interactive_no_second_loop_while_lock_active(monkeypatch, capsys, tmp_path):
    loop_root = _enable(tmp_path, monkeypatch)
    other = loop_root / "auto-other"; other.mkdir()
    (other / "ACTIVE.lock").write_text("123", encoding="utf-8")
    code, out = run(monkeypatch, capsys, {"transcript_path": "t", "session_id": "s2"},
                    tokens=130_000)
    assert code == 0 and "decision" not in (out or {})
    assert not (loop_root / ".pending-s2").exists()
