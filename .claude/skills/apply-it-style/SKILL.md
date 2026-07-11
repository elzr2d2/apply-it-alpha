---
name: apply-it-style
description: House coding style for apply-it. Use when writing or reviewing Python scripts, tests, dashboard code, renderers, tracker/status logic, hooks, skills, or small refactors in this repository.
---

# Apply It Style

Match the existing repo before introducing new patterns.

## Python

- Use Python 3.11, 4-space indentation, `snake_case`, and small public functions.
- Prefer `pathlib.Path`, `argparse`, dataclasses, Pydantic, and structured JSON/YAML over shell glue or ad hoc string parsing.
- Put type hints on public functions. Add `from __future__ import annotations` when it helps.
- Use standard library first. Add dependencies only when the benefit is clear and the human agrees.
- Use `Decimal` for money if money appears. Never use float for currency/rates.
- Surface errors clearly. Avoid bare `except:` blocks and silent fallbacks that hide bad data.
- Keep `scripts/` deterministic and inspectable. They should do bookkeeping only and must not call AI services or submit anything externally.

## Tests And Data

Use temp roots and fixtures for tests. Do not mutate real `jobs/`, `profile/`, or `data/` content in tests.

For tracker and status behavior, preserve idempotent updates and append-only history semantics unless a spec explicitly changes them.

## Dashboard And Generated Files

`dashboard/index.html` is generated from `data/jobs.json`. Change `scripts/build_dashboard.py` or the source data when changing dashboard behavior, then rebuild.

Do not edit generated job artifacts as a shortcut unless the task explicitly asks for artifact repair.

## Skills, Agents, And Hooks

Keep shared reusable behavior in `.agents/skills/`. Keep Claude-specific runtime wiring in `.claude/`. Keep Codex-specific runtime wiring in `.codex/`.

Skill `SKILL.md` frontmatter should contain only `name` and `description`; make descriptions precise because they control triggering.
