# Loop protocol (read carefully — you are one iteration of an autonomous loop)

> Note: `scripts/agent_loop.py` injects this file verbatim into every iteration's prompt — keep it compact.

You run headless inside an agent loop. The loop dir is in env `APPLYIT_LOOP_DIR`; your
iteration number is env `APPLYIT_LOOP_ITER`. A Stop hook enforces this exit contract —
you cannot end your turn until you satisfy it.

## Exit contract

Before finishing, write `<APPLYIT_LOOP_DIR>/status.json`:

```json
{"state": "done|continue|blocked", "iteration": <APPLYIT_LOOP_ITER as int>, "reason": "<one line>"}
```

- `done` — task fully complete and verified (tests pass). Loop stops.
- `continue` — context near dumbzone; you were told to hand off. REQUIRED: also write
  `<APPLYIT_LOOP_DIR>/handoff.md` (format below). A fresh session resumes from it.
- `blocked` — you genuinely cannot proceed without a human (missing approval, denied
  permission you cannot route around, ambiguous requirement). Explain in `reason`.

Never mark `done` with failing tests or partial work — use `continue` or `blocked`.

## handoff.md format

- **Goal** — original task, restated (from task.md or the previous handoff).
- **State** — what is finished and verified so far.
- **Files touched** — paths + one-line what/why.
- **Decisions** — choices made + rejected alternatives.
- **Next step** — the exact first action for the next session.
- **Suggested skills** — repo skills the next session should load.

Before writing a handoff: verify no background tasks/subagents are still running.

## Rules

- Repo guardrails, hooks, and CLAUDE.md hard rules all apply. Never touch submission
  or mail paths. If a permission is denied, work around it or report `blocked`.
- Keep scope tight: work the task, commit at natural checkpoints, don't start
  unrelated work.
