---
name: performance-analytics
description: Use when reviewing agent performance, after logging episodes, before planning from memory, or when the user asks for improvement suggestions over time.
---

# Performance Analytics

Use this skill to turn accumulated episodes and lessons into decision cues.

## Flow

1. Run the deterministic report:

```powershell
py scripts/performance_analytics.py --print
```

2. Read `memory/performance.md` before planning a product or development slice when the report
   mentions the active stage.
3. Treat suggestions as cues, not rules. Guardrails, truth audits, watchdog findings, tests, and
   explicit human decisions win over the report.
4. When a run finishes or a meaningful human decision happens, log the episode first, then refresh
   the report with the command above.

## What The Report Means

- `Improvement Suggestions`: deterministic heuristics from failures, recovered runs, and decisions.
- `Memory To Use Next`: lesson ids grouped by stage, so the orchestrator can load the right memory
  without rereading all of `memory/lessons.md`.
- `Recent Failures`: high-signal problems to check before repeating a similar stage.

Do not use this report to alter deterministic scorers, weaken tests, lower oracle thresholds, or
invent CV/application facts. It only steers agent judgment.
