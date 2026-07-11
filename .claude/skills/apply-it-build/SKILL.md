---
name: apply-it-build
description: Implementation workflow for apply-it development work. Use when implementing a scoped feature, fixing failing tests, refactoring a module, updating scripts/dashboard/rendering/tracker behavior, or carrying out a plan from an issue, TASK.md, or a PRD in this repository.
---

# Apply It Build

The implementing agent is the implementation and verification worker for apply-it. Keep work scoped, grounded in the repo, and easy for a reviewer or a human to review.

## Workflow

1. Re-ground before editing. Read `AGENTS.md`, the relevant source files, and any active spec in `.planning/` or ADR in `docs/adr/` that governs the change.
2. Turn the request into one or more vertical slices with a checkable done signal. If the task came from a Claude plan, implement the current slice only.
3. Use `apply-it-guardrails` before writes or shell commands, `apply-it-style` while editing, and `apply-it-testing` for tests.
4. Write the smallest useful test first when behavior is testable. Do not bulk-write speculative tests.
5. Implement minimal code to pass the slice. Avoid unrelated refactors, new dependencies, and hidden side effects.
6. Run the narrowest relevant verification command, then broaden when the blast radius justifies it.
7. Report files changed, verification run, and any residual risk.

## Two-Agent Boundary

Claude can plan, review, or explore while Codex implements, but do not let both write the same checkout at the same time. Use separate Git worktrees for parallel writing work, or make one agent explicitly read-only.

When handing off, write state to disk: goal, current slice, files touched, verification command, and next step. Prefer `TASK.md`, `.planning/`, or `.agents/skills/handoff/` formats over relying on chat history.

## Stop Conditions

Stop and ask the human when the scope would require changing protected personal data, weakening an oracle/label/test to pass, adding a dependency, submitting or sending anything externally, or making a destructive filesystem/git change.
