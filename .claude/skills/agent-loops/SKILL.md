---
name: agent-loops
description: Use when an agent might retry a failing subtask or a failed verification loop, to decide when to keep retrying versus escalate to a human.
---

# Agent loops (Ralph Wiggum: max 3, then escalate)

A loop is **plan -> act -> check -> evolve**, repeated against a *machine-checkable* done-signal.

## Rules
1. **Bounded.** Max **3** attempts on any single failing subtask. After the 3rd failure, stop and
   escalate — to a higher model (see `model-selection`) or to the human. Never loop indefinitely.
2. **Checkable done-signal required.** If you can't state a deterministic pass/fail (a command
   that exits 0, a grep that matches, a test that passes), you don't have a loop — you have a
   guess. Get the signal first, or escalate.
3. **Evolve, don't repeat.** Each attempt must change something informed by the last failure.
   Re-running the identical action expecting a different result is thrashing.
4. **Checkpoint to disk.** Record attempt count and last error in the plan/task state so a fresh
   session can pick up mid-loop (anti context-decay; see `context-and-memory`).

## Escalation message
State: the subtask, the done-signal, what was tried across the ≤3 attempts, and the last error.
Hand that to the higher model or the human — enough to continue without re-deriving context.

## Worked example — positioning scorer against the oracle
Subtask: make `scripts/positioning.py::select_positioning_mode` pass the oracle.
Done-signal: `py tests/oracle/run_oracle.py` exits 0 (per-mode recall ≥ 80%, no mode at 0%).

```
Attempt 1  plan  → keyword map: role terms → mode.
           act   → write first scorer.
           check → run_oracle.py: RED, recall 55%, "Automation/SDET" at 0%.
           evolve→ SDET JDs matched on company, not role; role must outweigh company.
Attempt 2  plan  → weight role-title terms above company-domain terms.
           act   → add role-priority tiebreak.
           check → run_oracle.py: RED, recall 78%, "AI Platform" 60%.
           evolve→ platform JDs lack obvious keywords; add infra/observability signals.
Attempt 3  plan  → extend platform lexicon (infra, tooling, observability).
           act   → extend map.
           check → run_oracle.py: RED, recall 79%, still one mode < 80%.
           STOP  → 3 attempts spent. Escalate — do NOT weaken a label to go green.
```

Escalation (attempt 3 → human/higher model):
> Subtask: positioning scorer → oracle green. Done-signal: `run_oracle.py` exit 0.
> Tried: (1) keyword map, (2) role>company weighting, (3) platform lexicon. Last: recall 79%,
> "AI Platform/Internal Tools" at 72%. Suspect the fixtures for that mode need a discriminating
> signal the keyword approach can't see. Need a human call: add a fixture, or accept a scorer
> heuristic change. Not weakening the label (guardrails).

Note what the loop did NOT do: re-run the same scorer hoping for a different number (thrashing),
loop a 4th time (unbounded), or edit `labels.json`/lower the recall bar to force green (reward-hack —
forbidden by `guardrails` + the positioning DoD).

## Rationalization table

| Excuse | Reality |
|---|---|
| "One more attempt, I'm close" | That's what attempt 2 said. The bound is 3, not "3 unless close" — close means escalate with the gap stated, not spend a 4th try |
| "The done-signal is too strict, I'll loosen it to pass" | The signal defines "done." Weakening it (lowering a threshold, editing a fixture/label) to force green is reward-hacking, not solving — forbidden by `guardrails` |
| "This attempt looked different, it's not really a repeat" | If nothing about the plan changed based on the last failure's evolve step, it's the same attempt re-run — thrashing, not iterating |
| "I'll skip the checkpoint, this loop won't get interrupted" | Sessions do get interrupted. Skipping the disk checkpoint means a fresh session re-derives everything instead of resuming — write attempt count + last error every time |

## Red flags — stop and escalate

- About to start a 4th attempt on the same subtask.
- About to edit the fixture/label/threshold that defines the done-signal, rather than the code.
- Re-running the identical action with no new information from the last failure.
- No done-signal exists yet and you're about to "just try something" anyway.
