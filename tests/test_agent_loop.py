"""agent_loop.py — supervisor loop, tested through main(argv) with monkeypatched iteration
runner / stub claude. Never spawns real `claude`; never calls the API."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "agent_loop", Path(__file__).resolve().parent.parent / "scripts" / "agent_loop.py")
agent_loop = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(agent_loop)


def test_loop_root_lives_outside_dot_claude():
    """Headless iterations cannot write under .claude/ (harness sensitive-file protection
    denies every write path), so a loop root there makes the status.json exit contract
    unsatisfiable — proven by the 2026-07-11 paid smoke run."""
    assert ".claude" not in agent_loop.LOOP_ROOT.parts


@pytest.fixture
def loop_root(tmp_path, monkeypatch):
    root = tmp_path / "loop-runs"
    monkeypatch.setattr(agent_loop, "LOOP_ROOT", root)
    return root


def test_enable_disable_autoloop(loop_root):
    assert agent_loop.main(["--enable-autoloop"]) == 0
    assert (loop_root / "AUTOLOOP_ENABLED").exists()
    assert agent_loop.main(["--disable-autoloop"]) == 0
    assert not (loop_root / "AUTOLOOP_ENABLED").exists()


def test_task_creates_run_dir_with_task_md(loop_root, monkeypatch, capsys):
    monkeypatch.setattr(agent_loop, "run_iteration", lambda *a, **k: 0)
    agent_loop.main(["--task", "do the thing", "--run-id", "r1", "--max-iters", "1"])
    assert (loop_root / "r1" / "task.md").read_text(encoding="utf-8") == "do the thing"


def test_echo_prints_command_and_spawns_nothing(loop_root, capsys):
    code = agent_loop.main(["--task", "t", "--run-id", "r1", "--max-iters", "2", "--echo"])
    out = capsys.readouterr().out
    assert code == 0 and "claude" in out and "-p" in out and "APPLYIT_LOOP_ITER=1" in out


def test_requires_task_or_existing_run(loop_root, capsys):
    assert agent_loop.main(["--run-id", "nope"]) == 1


def test_prompt_iter1_uses_task_later_uses_handoff(loop_root):
    run_dir = loop_root / "r1"; run_dir.mkdir(parents=True)
    (run_dir / "task.md").write_text("goal", encoding="utf-8")
    p1 = agent_loop.build_prompt(run_dir, 1)
    assert "goal" in p1
    (run_dir / "handoff.md").write_text("# handoff", encoding="utf-8")
    p2 = agent_loop.build_prompt(run_dir, 2)
    assert "handoff.md" in p2


def test_build_command_includes_headless_shell_allowlist():
    """Headless sessions have no interactive approver: acceptEdits alone auto-denies every
    shell command (alpha-phase2 run 2026-07-11 blocked on this, exit 2). The supervisor must
    pass a scoped --allowedTools list so verification and commits work unattended."""
    cmd = agent_loop.build_command("claude", "prompt")
    allowed = cmd[cmd.index("--allowedTools") + 1:]
    for rule in ("Bash(git add:*)", "Bash(git commit:*)", "Bash(git status:*)",
                 "Bash(py:*)", "Bash(python:*)", "Bash(npm:*)"):
        assert rule in allowed
    joined = " ".join(allowed)
    assert "push" not in joined and "rm" not in joined


# --- loop transitions, escalation, caps, lock ---

def scripted(loop_root, run_id, script):
    """script: list of (returncode, status_dict_or_None) per iteration."""
    calls = {"n": 0}
    def fake(claude_cmd, run_dir, iteration):
        rc, status = script[calls["n"]]
        calls["n"] += 1
        sj = run_dir / "status.json"
        if status is None:
            sj.unlink(missing_ok=True)
        else:
            sj.write_text(json.dumps(status), encoding="utf-8")
        return rc
    return fake, calls


def make_run(loop_root, run_id="r1"):
    run_dir = loop_root / run_id; run_dir.mkdir(parents=True)
    (run_dir / "task.md").write_text("goal", encoding="utf-8")
    return run_dir


def test_done_stops_loop_exit_0(loop_root, monkeypatch):
    make_run(loop_root)
    fake, calls = scripted(loop_root, "r1", [
        (0, {"state": "continue", "iteration": 1, "reason": "handoff"}),
        (0, {"state": "done", "iteration": 2, "reason": "complete"}),
    ])
    monkeypatch.setattr(agent_loop, "run_iteration", fake)
    assert agent_loop.main(["--run-id", "r1", "--max-iters", "5"]) == 0
    assert calls["n"] == 2


def test_blocked_exit_2(loop_root, monkeypatch):
    make_run(loop_root)
    fake, _ = scripted(loop_root, "r1",
                       [(0, {"state": "blocked", "iteration": 1, "reason": "need human"})])
    monkeypatch.setattr(agent_loop, "run_iteration", fake)
    assert agent_loop.main(["--run-id", "r1"]) == 2


def test_three_consecutive_failures_exit_3(loop_root, monkeypatch):
    make_run(loop_root)
    fake, calls = scripted(loop_root, "r1", [(1, None), (1, None), (1, None)])
    monkeypatch.setattr(agent_loop, "run_iteration", fake)
    assert agent_loop.main(["--run-id", "r1", "--max-iters", "10"]) == 3
    assert calls["n"] == 3


def test_failure_counter_resets_on_success(loop_root, monkeypatch):
    make_run(loop_root)
    fake, _ = scripted(loop_root, "r1", [
        (1, None), (1, None),
        (0, {"state": "continue", "iteration": 3, "reason": "ok"}),
        (1, None), (1, None),
        (0, {"state": "done", "iteration": 6, "reason": "ok"}),
    ])
    monkeypatch.setattr(agent_loop, "run_iteration", fake)
    assert agent_loop.main(["--run-id", "r1", "--max-iters", "10"]) == 0


def test_stale_iteration_status_counts_as_failure(loop_root, monkeypatch):
    make_run(loop_root)
    fake, _ = scripted(loop_root, "r1", [
        (0, {"state": "done", "iteration": 99, "reason": "stale"})] * 3)
    monkeypatch.setattr(agent_loop, "run_iteration", fake)
    assert agent_loop.main(["--run-id", "r1"]) == 3


def test_stale_status_from_previous_run_is_cleared(loop_root, monkeypatch):
    """Re-running a blocked/done run reuses iteration numbers, so a leftover status.json
    (state=blocked, iteration=1) would masquerade as the new iteration 1's verdict. The
    supervisor must clear it before each iteration; an iteration that writes nothing is
    then a failure, not a phantom 'blocked'."""
    run_dir = make_run(loop_root)
    (run_dir / "status.json").write_text(json.dumps(
        {"state": "blocked", "iteration": 1, "reason": "previous run"}), encoding="utf-8")
    monkeypatch.setattr(agent_loop, "run_iteration", lambda *a, **k: 0)
    assert agent_loop.main(["--run-id", "r1", "--max-iters", "1"]) == 4


def test_max_iters_exit_4(loop_root, monkeypatch):
    make_run(loop_root)
    fake, _ = scripted(loop_root, "r1", [
        (0, {"state": "continue", "iteration": i, "reason": "more"}) for i in (1, 2)])
    monkeypatch.setattr(agent_loop, "run_iteration", fake)
    assert agent_loop.main(["--run-id", "r1", "--max-iters", "2"]) == 4


def test_active_lock_refuses_second_start_exit_5(loop_root, monkeypatch):
    run_dir = make_run(loop_root)
    (run_dir / "ACTIVE.lock").write_text("999", encoding="utf-8")
    assert agent_loop.main(["--run-id", "r1"]) == 5


def test_lock_removed_after_run(loop_root, monkeypatch):
    run_dir = make_run(loop_root)
    fake, _ = scripted(loop_root, "r1",
                       [(0, {"state": "done", "iteration": 1, "reason": "ok"})])
    monkeypatch.setattr(agent_loop, "run_iteration", fake)
    agent_loop.main(["--run-id", "r1"])
    assert not (run_dir / "ACTIVE.lock").exists()


# --- subprocess integration: real run_iteration against a stub executable ---

STUB = r'''
import json, os, sys
run_dir = os.environ["APPLYIT_LOOP_DIR"]
it = int(os.environ["APPLYIT_LOOP_ITER"])
state = "continue" if it < 2 else "done"
with open(os.path.join(run_dir, "status.json"), "w", encoding="utf-8") as f:
    json.dump({"state": state, "iteration": it, "reason": "stub"}, f)
if state == "continue":
    with open(os.path.join(run_dir, "handoff.md"), "w", encoding="utf-8") as f:
        f.write("# handoff from stub")
print("stub ran iter", it)
'''


def test_end_to_end_with_stub_claude(loop_root, tmp_path):
    stub = tmp_path / "stub_claude.py"
    stub.write_text(STUB, encoding="utf-8")
    make_run(loop_root, "e2e")
    code = agent_loop.main([
        "--run-id", "e2e", "--max-iters", "3",
        "--claude-cmd", f'"{sys.executable}" "{stub}"'])
    assert code == 0
    run_dir = loop_root / "e2e"
    assert (run_dir / "iter-1.log").exists() and (run_dir / "iter-2.log").exists()
    assert "stub ran iter 1" in (run_dir / "iter-1.log").read_text(encoding="utf-8")
