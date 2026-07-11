import importlib.util
from pathlib import Path


def load_session_context():
    path = Path(__file__).resolve().parents[1] / ".claude" / "hooks" / "session_context.py"
    spec = importlib.util.spec_from_file_location("session_context", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_compact_handoff_keeps_resume_sections_and_skips_done_items():
    session_context = load_session_context()
    note = """# Handoff - Current work

State: useful state.

## Goal
Verbose historical goal that should not be injected.

## Next
1. **DONE:** Old completed task.
   Long completed detail.
   - Nested completed detail.
2. Run the focused verification.

## Open design questions
Should the optional path stay deferred?

## Still-open OTHER workstream
Continue the globex application review.
"""

    summary = session_context.compact_handoff(note)

    assert "# Handoff - Current work" in summary
    assert "Run the focused verification." in summary
    assert "Should the optional path stay deferred?" in summary
    assert "Continue the globex application review." in summary
    assert "Old completed task" not in summary
    assert "Nested completed detail" not in summary
    assert "Verbose historical goal" not in summary


def test_compact_handoff_ignores_archived_block_below_separator():
    session_context = load_session_context()
    note = """# Handoff - Globex submit-and-verify is the live task

## ▶ IMMEDIATE TASK (next session, in order)
1. Ask El: did the Globex submit happen?
2. Verify the Greenhouse receipt via Gmail.

---

## Previous handoff - Claude startup token trim applied

## Next

- Stale next item that must not surface.

## Blockers

Stale blocker that must not surface.
"""

    summary = session_context.compact_handoff(note)

    assert "Ask El: did the Globex submit happen?" in summary
    assert "Verify the Greenhouse receipt via Gmail." in summary
    assert "Stale next item" not in summary
    assert "Stale blocker" not in summary


def test_compact_handoff_is_capped():
    session_context = load_session_context()
    note = "# Handoff\n\n## Open design questions\n" + ("x" * 5000)

    summary = session_context.compact_handoff(note)

    assert len(summary) <= session_context.HANDOFF_MAX_CHARS
    assert summary.endswith("[handoff truncated]")


def test_compact_performance_keeps_decision_sections():
    session_context = load_session_context()
    note = """# Performance Analytics

Last updated: 2026-07-03T00:00:00Z
Episodes analyzed: 3 (2 pass, 1 fail)

## Hot Spots

Noisy counts that should stay out of startup.

## Improvement Suggestions

1. Before cv-tailor, use claim-fidelity.

## Memory To Use Next

- tailor: claim-fidelity (promoted, importance 9)

## Recent Failures

- 2026-07-02 [tailor/truth-auditor] job-a: unsupported claim

## Recovered Runs

- old detail that should stay out
"""

    summary = session_context.compact_performance(note)

    assert "Episodes analyzed: 3" in summary
    assert "Before cv-tailor, use claim-fidelity." in summary
    assert "claim-fidelity" in summary
    assert "unsupported claim" in summary
    assert "Noisy counts" not in summary
    assert "old detail" not in summary
