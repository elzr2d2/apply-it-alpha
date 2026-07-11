---
name: apply-it-testing
description: Apply-it test discipline and commands. Use when adding or repairing pytest/Hypothesis tests, validating tracker/status/dashboard/rendering/guardrail behavior, running the positioning oracle, or deciding the smallest useful verification for a code change.
---

# Apply It Testing

Tests should prove behavior through public interfaces, not implementation details. For TDD mechanics, use `.agents/skills/tdd/`.

## Commands

```powershell
py -m pytest
py -m pytest tests/test_status_cli.py::test_valid_transition_updates_meta_and_tracker_and_logs_history
py tests/oracle/run_oracle.py
```

Use the oracle only when working on discovery or positioning logic.

## Test Rules

- Add or update tests for tracker behavior, guardrails, rendering, dashboard output, status transitions, and positioning logic.
- Use temp roots and fixtures. Do not mutate real `jobs/`, `profile/`, or `data/` in tests.
- Keep expected values independent: known-good literals, worked examples, specs, or fixtures. Do not recompute expected values with the same algorithm under test.
- Prefer one behavior per test. Name tests by behavior, such as `test_same_id_replaces_not_duplicates`.
- Use Hypothesis where input invariants matter, such as slug safety or model round trips.
- Report honestly when verification was not run.

## Windows Note

Use the `py` launcher. If dashboard tests hit a console/file encoding issue, first check whether it is the known Windows encoding artifact before treating it as a product regression.
