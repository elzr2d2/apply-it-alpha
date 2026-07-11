---
name: model-selection
description: Use when choosing a model for an agent role, or deciding whether to escalate or downgrade a model under load or failure.
---

# Model selection & fallbacks

Agents declare a model **alias** in frontmatter (`opus`|`sonnet`|`haiku`) — never a dated model
string, so nothing rots when models are renamed.

| Role | Primary | Fallback 1 | Fallback 2 | Rule |
|---|---|---|---|---|
| architect / watchdog | opus | sonnet | — | Reasoning & audit. Drop to sonnet only under load; **never** to haiku. |
| builder / test-engineer | sonnet | haiku | — | Implementation. Drop to haiku only for small, fully-specified slices. |
| runner | haiku | sonnet | — | Mechanics. Escalate up on repeated failure. |

**The two directions:**
- Fall **down** for *load* (rate limit / availability) — accept slightly weaker on easy work.
- Escalate **up** for *failure* (a task keeps failing) — a bigger model, not blind retries.

Reasoning (design, audit, hard debugging) stays high. Mechanics (format, rename, run) go low.
Pair this with `agent-loops`: after 3 failed attempts, escalate the model or the human.
