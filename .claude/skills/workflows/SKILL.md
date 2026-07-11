---
name: workflows
description: Use when orchestrating multi-agent work, handing off between agents, or wiring a new pipeline.
---

# Workflows

apply-it runs two agent tracks. Each is orchestrated by the main session; sub-agents do one job
and hand off.

## General agentic loop (both tracks instantiate this)
Every apply-it pipeline is the same shape. Know it so a new pipeline drops in without reinventing it.

```
  ORCHESTRATOR (main session — never does the work itself, only routes)
        │  1. FRAME    state the goal + a machine-checkable done-signal (see agent-loops)
        │  2. PLAN     a read-only planner splits it into ordered, verifiable slices
        ▼
   ┌─► 3. DELEGATE  hand ONE slice to a doer agent (+ the handoff contract below)
   │    4. VERIFY    an INDEPENDENT auditor returns PASS/FAIL vs the done-signal
   │    5. GATE      FAIL → back to the doer with the findings ─┐
   └────────────────  (Ralph loop: max 3, then escalate) ◄──────┘
        │  PASS
        ▼
     6. INTEGRATE  next slice, or done. 7. REPORT to human: what changed, files, verification.
```

Invariants for every track:
- **Orchestrator routes, doesn't do.** Planning/auditing agents are **read-only**; only the doer writes.
- **Separation of powers.** Whoever verifies is never whoever built (truth-auditor ≠ cv-tailor,
  watchdog ≠ builder). That independence is what makes the gate honest.
- **Done-signal before code.** No deterministic pass/fail → no loop, only a guess (`agent-loops`).
- **Human-in-the-loop at the edges.** Human supplies inputs/decisions and receives drafts. Agents
  submit only after per-job human review + recorded approval, never send, never touch protected
  paths (`guardrails`).
- **Disk is memory.** State lives in plan/task files so a fresh session resumes mid-loop
  (`context-and-memory`).
- **Performance notes steer, never rule.** Use `memory/performance.md` to decide which prior
  lessons/failure details to consult, but never let it override guardrails, tests, audits, or human
  approval.

The two tracks below are just this loop with different doers, auditors, and done-signals.

## Product track — `/apply`
`job-analyst` -> `cv-tailor` -> `truth-auditor` (loop back to cv-tailor on FAIL) ->
`application-reviewer` (CV pass) -> `cover-letter-writer` -> `application-reviewer` (letter pass).
Truthfulness law governs every step; auditor/reviewer are the gates. See CLAUDE.md for the canonical
pipeline (incl. the 3-iteration cap on each review loop).

## Development track — `/build`
`architect` (plan) -> `builder` (implement one slice) -> `watchdog` (audit).
- On watchdog **FAIL**, return to builder with the violation list. Repeat under the `agent-loops`
  policy (max 3 iterations, then escalate).
- `runner` handles mechanical trivia; `test-engineer` adds/repairs tests.

## Handoff contract
Every handoff carries: the goal + done-signal, the current subtask, files touched, and how to
verify. Write state to disk (a plan file / task list), not to memory — a fresh session must be
able to resume. See `context-and-memory` and `.agents/skills/handoff/`.

After logging evaluator or human-decision episodes, refresh the performance note:

```powershell
py scripts/performance_analytics.py --print
```

## Roles vs skills
Agent = *who + which model* (`.claude/agents/`). Skill = *what good looks like* (`.claude/skills/`).
Hook = *automatic side effect* (`.claude/hooks/`). Script = *dumb deterministic glue* (`scripts/`).
