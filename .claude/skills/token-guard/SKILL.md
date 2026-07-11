---
name: token-guard
description: Use when work is long-running, token spend is climbing, or the token_guard hook nudges.
---

# Token guard

Context *size* degrades quality (see `context-hygiene`); token *spend* costs money and time. Guard both.

- **Right model for the job.** Mechanics (format, rename, run, simple edits) go to `haiku`/`runner`;
  keep `opus` for design and audit. See `model-selection`. Don't audit a typo with Opus.
- **Summarize before handoff.** Pass a distilled state to the next agent/session, not the whole
  transcript. A good handoff is a page, not a history.
- **Don't re-read large files.** Read once, note what matters, work from the note. Grep for the line
  you need instead of re-reading the file.
- **Cap fan-out.** Spawning N sub-agents multiplies spend. Batch related work; prefer one focused
  agent over five speculative ones.
- **Prefer deterministic scripts over LLM turns** for anything mechanical — `scripts/` are free and
  exact; an AI turn is neither.
- **The `token_guard` hook** nudges when a soft cumulative budget is crossed (env
  `TOKENGUARD_WARN_AT`). It never blocks — it's a reminder to downshift or `/clear`.
