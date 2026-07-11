---
name: dev-language
description: Use when choosing syntax, types, or a library for new or edited Python/TypeScript/Java code — which language idiom or house convention applies, not general code hygiene.
---

# Dev language style

Python is the default (repo is Python ≥3.11: pydantic v2 + pyyaml, see `pyproject`). Match it.

## Python house rules
- **Type hints on every public function** — params and return. `from __future__ import annotations`
  so `list[X]` / `X | None` work everywhere (as `scripts/model.py` does).
- **Money is never `float`.** Use `decimal.Decimal` for any currency/amount/rate. Floats silently
  round money wrong. (apply-it has no money code today — this is the rule for when it does.)
- **Validate at the edge with pydantic** — parse untrusted/JSON input into a `BaseModel`
  (`Job` in `scripts/model.py`), don't hand-check dicts downstream.
- **`pathlib.Path`, not `os.path`.** Build paths from an anchored root
  (`ROOT = Path(__file__).resolve().parent.parent`, as the scripts do).
- **f-strings** for formatting; no `%` or `.format()`.
- Standard-lib first (`json`, `datetime`, `argparse`); add a dep only when it earns its place.

## Secondary languages
- **TypeScript** (the dashboard is vanilla JS in one file — see `frontend`): `const`/`let`, no `var`;
  strict types if a build is ever added; no framework unless justified.
- **Java**: constructor injection, `Optional` over null, `BigDecimal` for money (same law as Decimal).
