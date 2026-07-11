---
name: testing
description: How this repo tests — pytest + hypothesis, one behavior at a time through the public interface. Use when adding or repairing tests, or building a feature test-first.
---

# Testing

Philosophy is vendored — read `.agents/skills/tdd/` for red-green-refactor, vertical slices,
behavior-through-public-interface, and the tautological-test warning. This skill is the local wiring.

## Stack & conventions
- **pytest** for tests; **hypothesis** for property tests where inputs have invariants
  (e.g. `slug()` output is always lowercase + hyphen-safe; a `Job` round-trips through pydantic).
- Tests exercise the **public interface** (a script's CLI, a function's signature, `Job.model_validate`),
  never private internals — so a refactor doesn't break them.
- **Vertical slices, not horizontal.** One test → minimal code to pass → next. Never write all tests
  then all code.
- **No tautological tests.** The expected value comes from an independent source (a worked example,
  a known-good literal, the spec) — never recomputed the way the code computes it.

## Reality check
`tests/` already covers most pure logic (`slug()`, tracker upsert-by-id, status validation, `Job`
validation, discovery, learning regression). Run `py -m pytest` before treating a change as done;
`py tests/oracle/run_oracle.py` is the separate positioning done-signal (see `repo-ops`). The
`test-engineer` agent owns adding/repairing coverage for new work.
