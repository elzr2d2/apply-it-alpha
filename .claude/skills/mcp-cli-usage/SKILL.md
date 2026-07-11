---
name: mcp-cli-usage
description: Use before running any shell command, MCP tool, or script on this machine.
---

# MCP & CLI usage

- **Read-only by default.** Inspect with `ls`, `git status`, `git log`, `git diff`, `cat`/`Read`
  before changing anything. Confirm before any write, delete, bulk rewrite, or history edit
  (guardrail 5).
- **Prefer the scripts over ad-hoc shell.** Use `scripts/add_job.py`, `scripts/status.py`,
  `scripts/build_dashboard.py` — they keep `meta.json` and `data/jobs.json` in sync and trigger the
  dashboard hook. Hand-editing JSON risks breaking the tracker invariant (see `backend-db`).
- **Use the `py` launcher on Windows.** On this machine `python`/`python3` resolve to Microsoft
  Store alias stubs (not a real interpreter) — commands and hooks registered as `python3` silently
  no-op. Run `py scripts/…` and verify the interpreter in `.claude/settings.json` if a hook didn't fire.
- **Quote every path.** Windows paths have spaces (`C:\Users\...\AppData\...`) — always quote
  arguments and use absolute paths.
- **Approval-gated submit.** Shell that drives a browser against a job site or submits an application
  passes `no_autosubmit.py` only when it references a job with a fresh per-job human-approval marker
  (see `guardrails` rule 2). Without approval: produce drafts; the human submits.
- **Don't route around a hook.** If a PreToolUse hook blocks you (exit 2), fix the cause.
