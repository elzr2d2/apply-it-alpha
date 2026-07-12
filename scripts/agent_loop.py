#!/usr/bin/env python3
"""agent_loop.py — supervisor for the agentic dumbzone-handoff loop.

Loops headless `claude -p` sessions; each iteration gets a fresh context and resumes from
the previous iteration's handoff.md. The Stop hook (stop_dumbzone_handoff.py, headless
mode) guarantees every iteration ends in status.json: done | continue+handoff | blocked.
Design: docs/plans/2026-07-11-agentic-loop-design.md. No AI calls happen here — this
script only supervises subprocesses; guardrail hooks fire inside each claude session.

Exit codes: 0 done, 1 usage error, 2 blocked (human needed), 3 failure escalation,
4 max-iters reached, 5 run already active (lock).
"""
import argparse
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Outside .claude/ on purpose: headless iterations must write status.json/handoff.md here,
# and the harness denies every write under .claude/ (sensitive-file protection).
LOOP_ROOT = ROOT / ".loop-runs"
PROTOCOL_PATH = ROOT / "scripts" / "loop_protocol.md"
MAX_CONSECUTIVE_FAILURES = 3


def build_prompt(run_dir: Path, iteration: int) -> str:
    protocol = PROTOCOL_PATH.read_text(encoding="utf-8")
    task_path, handoff_path = run_dir / "task.md", run_dir / "handoff.md"
    if handoff_path.exists():
        head = (f"Read the handoff at {handoff_path}"
                + (f" and the original task at {task_path}" if task_path.exists() else "")
                + ". Continue the work from where the handoff leaves off.")
    else:
        head = f"Task:\n{task_path.read_text(encoding='utf-8')}"
    return f"{head}\n\n{protocol}"


# Headless sessions have no interactive approver: acceptEdits alone auto-denies every
# shell command, which stalls verification and commits (alpha-phase2 run 2026-07-11,
# blocked exit 2). Scope: git inspect+commit, Python/pytest, npm (check_release.py needs
# it). Deliberately absent: git push, deletes, network tools. Guardrail hooks still fire
# inside each session and remain authoritative.
HEADLESS_ALLOWED_TOOLS = [
    "Bash(git status:*)", "Bash(git diff:*)", "Bash(git log:*)",
    "Bash(git add:*)", "Bash(git commit:*)",
    "Bash(py:*)", "Bash(python:*)", "Bash(npm:*)",
]


def build_command(claude_cmd: str, prompt: str) -> list[str]:
    return shlex.split(claude_cmd) + [
        "-p", prompt, "--permission-mode", "acceptEdits", "--output-format", "json",
        "--allowedTools", *HEADLESS_ALLOWED_TOOLS]


def run_iteration(claude_cmd: str, run_dir: Path, iteration: int) -> int:
    cmd = build_command(claude_cmd, build_prompt(run_dir, iteration))
    env = {**os.environ,
           "APPLYIT_LOOP_DIR": str(run_dir), "APPLYIT_LOOP_ITER": str(iteration)}
    log = run_dir / f"iter-{iteration}.log"
    with log.open("w", encoding="utf-8") as f:
        return subprocess.run(cmd, env=env, cwd=str(ROOT),
                              stdout=f, stderr=subprocess.STDOUT).returncode


def read_status(run_dir: Path):
    try:
        doc = json.loads((run_dir / "status.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    return doc if isinstance(doc, dict) else None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--task", help="task text (new run)")
    ap.add_argument("--task-file", type=Path, help="file containing the task (new run)")
    ap.add_argument("--run-id", help="run dir name under .loop-runs (resume or new)")
    ap.add_argument("--max-iters", type=int, default=10)
    ap.add_argument("--claude-cmd", default="claude", help="command to launch claude")
    ap.add_argument("--echo", action="store_true", help="dry-run: print commands only")
    ap.add_argument("--enable-autoloop", action="store_true")
    ap.add_argument("--disable-autoloop", action="store_true")
    args = ap.parse_args(argv)

    LOOP_ROOT.mkdir(parents=True, exist_ok=True)
    marker = LOOP_ROOT / "AUTOLOOP_ENABLED"
    if args.enable_autoloop:
        marker.touch()
        print(f"auto-loop enabled ({marker})")
        return 0
    if args.disable_autoloop:
        marker.unlink(missing_ok=True)
        print("auto-loop disabled")
        return 0

    if not args.run_id and not (args.task or args.task_file):
        print("need --task/--task-file and/or --run-id", file=sys.stderr)
        return 1
    run_dir = LOOP_ROOT / (args.run_id or "run-manual")
    task_text = (args.task_file.read_text(encoding="utf-8")
                 if args.task_file else args.task)
    if task_text:
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "task.md").write_text(task_text, encoding="utf-8")
    if not run_dir.is_dir() or not (
            (run_dir / "task.md").exists() or (run_dir / "handoff.md").exists()):
        print(f"run dir {run_dir} has neither task.md nor handoff.md", file=sys.stderr)
        return 1

    lock = run_dir / "ACTIVE.lock"
    if lock.exists():
        print(f"run {run_dir.name} already active ({lock}); remove the lock if stale",
              file=sys.stderr)
        return 5
    lock.write_text(str(os.getpid()), encoding="utf-8")
    try:
        return loop(args, run_dir)
    finally:
        lock.unlink(missing_ok=True)


def loop(args, run_dir: Path) -> int:
    failures = 0
    for iteration in range(1, args.max_iters + 1):
        if args.echo:
            cmd = build_command(args.claude_cmd, build_prompt(run_dir, iteration))
            print(f"APPLYIT_LOOP_ITER={iteration} {' '.join(cmd[:1] + cmd[3:])}")
            continue
        print(f"[agent_loop] iteration {iteration} starting")
        # A re-run reuses iteration numbers; a leftover status.json would masquerade
        # as this iteration's verdict.
        (run_dir / "status.json").unlink(missing_ok=True)
        rc = run_iteration(args.claude_cmd, run_dir, iteration)
        status = read_status(run_dir)
        if rc != 0 or status is None or int(status.get("iteration", -1)) != iteration:
            failures += 1
            print(f"[agent_loop] iteration {iteration} failed "
                  f"(rc={rc}, status={'ok' if status else 'missing'}); "
                  f"consecutive failures={failures}", file=sys.stderr)
            if failures >= MAX_CONSECUTIVE_FAILURES:
                print("[agent_loop] escalating: 3 consecutive failures", file=sys.stderr)
                return 3
            continue
        failures = 0
        state = status.get("state")
        print(f"[agent_loop] iteration {iteration}: {state} — {status.get('reason', '')}")
        if state == "done":
            return 0
        if state == "blocked":
            return 2
        # state == continue -> next iteration resumes from handoff.md
    if args.echo:
        return 0
    print(f"[agent_loop] max iterations ({args.max_iters}) reached", file=sys.stderr)
    return 4


if __name__ == "__main__":
    sys.exit(main())
