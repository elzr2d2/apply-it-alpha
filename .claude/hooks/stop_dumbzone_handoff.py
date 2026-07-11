#!/usr/bin/env python3
"""Stop hook: agentic dumbzone-handoff loop (docs/plans/2026-07-11-agentic-loop-design.md).

Headless mode (APPLYIT_LOOP_DIR set): every loop iteration must end with a status.json
for the current iteration — done | continue (+handoff.md) | blocked. Interactive mode:
past the dumbzone threshold, drive handoff-then-spawn when auto-loop is enabled,
otherwise warn only. Honors stop_hook_active as an infinite-block failsafe.
"""
import importlib.util
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Outside .claude/ on purpose — must stay in sync with scripts/agent_loop.py LOOP_ROOT.
LOOP_ROOT = ROOT / ".loop-runs"
HANDOFF_AT = int(os.environ.get("DUMBZONE_HANDOFF_AT", "120000"))

_dz_spec = importlib.util.spec_from_file_location(
    "dumbzone_detector", Path(__file__).resolve().parent / "dumbzone_detector.py")
_dz = importlib.util.module_from_spec(_dz_spec)
_dz_spec.loader.exec_module(_dz)
context_tokens = _dz.context_tokens

VALID_STATES = ("done", "continue", "blocked")


def block(reason: str):
    print(json.dumps({"decision": "block", "reason": reason}))
    sys.exit(0)


def allow(system_message: str | None = None):
    if system_message:
        print(json.dumps({"systemMessage": system_message}))
    sys.exit(0)


def read_status(run_dir: Path):
    try:
        doc = json.loads((run_dir / "status.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    return doc if isinstance(doc, dict) else None


def handoff_instruction(run_dir: Path, iteration: int) -> str:
    return (
        f"Dumbzone reached. Verify no background tasks or subagents are still running, then "
        f"write a handoff to {run_dir / 'handoff.md'} with sections: Goal, State, Files "
        f"touched, Decisions, Next step, Suggested skills. Then write "
        f"{run_dir / 'status.json'} as "
        f'{{"state": "continue", "iteration": {iteration}, "reason": "<one line>"}}. Then stop.'
    )


def headless(data: dict, run_dir: Path):
    iteration = int(os.environ.get("APPLYIT_LOOP_ITER", "0"))
    status = read_status(run_dir)
    if status and status.get("state") in VALID_STATES \
            and int(status.get("iteration", -1)) == iteration:
        if status["state"] == "continue" and not (run_dir / "handoff.md").exists():
            if data.get("stop_hook_active"):
                allow("loop failsafe: continue without handoff.md; wrapper will retry")
            block(f"status says continue but {run_dir / 'handoff.md'} is missing. "
                  + handoff_instruction(run_dir, iteration))
        allow()
    if data.get("stop_hook_active"):
        allow("loop failsafe: exit contract unmet after a block; wrapper will retry")
    tokens = context_tokens(data.get("transcript_path", "")) or 0
    if tokens >= HANDOFF_AT:
        block(handoff_instruction(run_dir, iteration))
    block(
        f"Loop exit contract unmet: no status.json for iteration {iteration}. Either keep "
        f"working the task, or write {run_dir / 'status.json'} with state=done (task complete "
        f"and verified) or state=blocked (cannot proceed without a human; explain in reason)."
    )


def autoloop_enabled() -> bool:
    return (os.environ.get("APPLYIT_AUTO_LOOP") == "1"
            or (LOOP_ROOT / "AUTOLOOP_ENABLED").exists())


def spawn_wrapper(run_dir: Path):
    cmd = [sys.executable, str(ROOT / "scripts" / "agent_loop.py"), "--run-id", run_dir.name]
    kwargs = {"stdout": (run_dir / "spawn.log").open("w", encoding="utf-8"),
              "stderr": subprocess.STDOUT, "cwd": str(ROOT)}
    if os.name == "nt":
        kwargs["creationflags"] = (subprocess.DETACHED_PROCESS
                                   | subprocess.CREATE_NEW_PROCESS_GROUP)
    else:
        kwargs["start_new_session"] = True
    subprocess.Popen(cmd, **kwargs)


def any_active_lock() -> bool:
    return any(LOOP_ROOT.glob("*/ACTIVE.lock"))


def trigger(data: dict, tokens: int):
    session = data.get("session_id", "unknown")
    pending = LOOP_ROOT / f".pending-{session}"
    if pending.exists():
        run_dir = LOOP_ROOT / pending.read_text(encoding="utf-8").strip()
        status = read_status(run_dir)
        if (status and status.get("state") == "continue"
                and (run_dir / "handoff.md").exists()):
            spawn_wrapper(run_dir)
            pending.unlink()
            allow(f"🔁 Loop took over: run {run_dir.name}. Log: {run_dir}/iter-1.log. "
                  f"This session is retired — /clear or close it; don't keep working here.")
        if data.get("stop_hook_active"):
            allow(f"Handoff for run {run_dir.name} not completed; loop not started. "
                  f"Write it manually or resume with: py scripts/agent_loop.py --run-id {run_dir.name}")
        block(handoff_instruction(run_dir, 0))
    if any_active_lock():
        allow(f"Dumbzone (~{tokens // 1000}K tokens), but a loop run is already active — "
              f"not spawning a second. Wrap up and /clear.")
    run_id = "auto-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    run_dir = LOOP_ROOT / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    pending.write_text(run_id, encoding="utf-8")
    block(handoff_instruction(run_dir, 0))


def interactive(data: dict):
    tokens = context_tokens(data.get("transcript_path", ""))
    if tokens is None or tokens < HANDOFF_AT:
        allow()
    if not autoloop_enabled():
        allow(f"Dumbzone (~{tokens // 1000}K tokens). Auto-loop is disabled; consider a "
              f"handoff + /clear, or enable with: py scripts/agent_loop.py --enable-autoloop")
    trigger(data, tokens)  # Task 5


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    loop_dir = os.environ.get("APPLYIT_LOOP_DIR")
    if loop_dir:
        headless(data, Path(loop_dir))
    interactive(data)


if __name__ == "__main__":
    main()
