---
name: solid-clean-code
description: Use when deciding where a module boundary, interface, or abstraction goes, whether a seam is real yet, or how to name a function/class — not general code hygiene.
---

# SOLID & clean code (practical, not dogma)

Apply SOLID **when it makes the code clearer**, not as ceremony. For the full vocabulary
(module, interface, depth, seam, leverage) defer to `.agents/skills/codebase-design/` — don't
restate it here; run that skill when designing an interface.

- **Deep modules.** Small interface, lots of behavior behind it. Ask: fewer methods? simpler params?
  more complexity hidden? A module earns its keep if deleting it makes complexity reappear across
  N callers (the deletion test).
- **Names carry intent.** A name should say what/why, not how. `upsert_tracker`, `slug` read as
  what they do.
- **When NOT to abstract.** One caller = no seam yet. "One adapter is a hypothetical seam; two is a
  real one." Don't add an interface until something actually varies across it. Duplication is
  cheaper than the wrong abstraction.
- **Single responsibility at the function level first**, class/module level second.
- **Accept dependencies, return results** — makes code testable (see `testing`) without mocks.

SOLID serves readability and change-cost. If a principle is fighting clarity here, clarity wins.
