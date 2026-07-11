# Episode signal vocab stays FAIL-first; extend only when the loop is proven

**Status:** accepted (2026-07-02)

**Context.** Wiring `capture()` into the orchestrator prompts (`apply.md` → `truth-auditor`,
`build.md` → `watchdog`) raised the obvious next ask: also capture `job-analyst` (apply/maybe/skip)
and `application-reviewer` (PASS/REVISE) verdicts. Neither maps to the current signal vocab
`{oracle, watchdog, truth-auditor, human, tracker}` (`scripts/episodes.py`). An architect consult
weighed the extension against the MVP done-line (capture → reflect → one regression flip), which has
**not yet been exercised on a single real FAIL**.

**Decision.**
1. Do **not** extend the signal vocab now — DEFER until one real FAIL has been harvested and
   `reflector` has proposed one sane lesson from it (`HANDOFF.md` step 2).
2. When it is extended, add **only `application-reviewer`** (REVISE returns routed findings tied to
   offending text — the same `pass:false` shape `reflector` consumes).
3. **Never** add `job-analyst` apply/maybe/skip as a signal: a decision is not a pass/fail of a run
   step, `skip` is a correct outcome (not "something went wrong"), and it is the pipeline signal
   closest to the positioning outcome ADR-0002 fenced off — highest firewall risk, lowest reflected value.

Parked implementation plan: `.planning/SIGNAL-VOCAB-REVISE-PLAN.md`.

**Why.** Widening surface area before the loop is proven end-to-end is diffusion — the learning
loop's stated #1 risk (ADR-0001). truth-auditor + watchdog already cover the `pass:false` path the
reflector consumes, so the FAIL-first vocab is sufficient for the MVP done-line. The one genuine
design hole in any extension is hook parity: a subagent verdict is not a file write, so
`capture_episode.py` (path-keyed, `signal=tracker`) structurally cannot emit it — the honest fix is
to document the writer-emitted vs orchestrator-emitted split, not fake an artifact convention.

**Considered and rejected.** *Extend to job-analyst + application-reviewer now* (schema churn across
5 files + hook + tests before the loop earns it; ADR-0002 proximity for job-analyst — vetoed).
*Force job-analyst decisions into `passed:bool`* (invents a bogus skip=fail mapping the reflector is
told to decline — vetoed). *Leave vocab permanently FAIL-only* (loses genuine REVISE provenance once
the loop is proven — deferred, not rejected).
