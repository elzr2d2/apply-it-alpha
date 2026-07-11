---
description: Update and show agent performance analytics from memory episodes.
---

Update the performance analytics note from accumulated episodes and lessons:

```powershell
py scripts/performance_analytics.py --print
```

Use the `performance-analytics` skill while interpreting the output. Treat the suggestions as
decision cues only; guardrails, tests, audits, and explicit human approval remain authoritative.
