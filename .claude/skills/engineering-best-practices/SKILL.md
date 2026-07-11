---
name: engineering-best-practices
description: Use whenever writing or reviewing any code change in this repo, as the baseline hygiene check every change must pass regardless of language or module.
---

# Engineering best practices

- **Small functions, one job.** If you can't name it without "and", split it.
- **Explicit over implicit.** No hidden side effects; state what a change does and why
  (mirrors the guardrail). A reader should predict behavior from the signature.
- **No magic values.** Name constants (see `STATUSES`/`COLUMNS`/`VALID` in the scripts) instead of
  scattering literals. One source of truth per fact.
- **Surface errors, don't swallow.** Fail loud and early — the scripts `sys.exit(msg)` on bad input
  rather than limping on. No bare `except:` that hides the cause.
- **Config over hardcoding.** Behavior that should vary lives in data/config the human controls
  (`.claude/hooks/protected_paths.json`, `preferences.yaml`), not baked into code.
- **Deterministic glue stays dumb.** `scripts/` never calls an AI — it does bookkeeping only.
  Keep that separation: intelligence in agents/skills, mechanics in scripts.
- **Idempotent where you can.** Re-running `add_job.py` upserts by `id` rather than duplicating.
- **Read before you write.** Ground every change in a file you actually read (path + line).
