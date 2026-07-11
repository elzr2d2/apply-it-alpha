# Decision memory is a lesson subtype, not a separate graph system

**Status:** accepted

**Context.** A proposal ("Decision Graph Memory") suggested a standalone 4-module system with a
graph DB, ~10 node types, ~10 edge types, and an embedding index — to learn how the user decides.
The repo already has a designed (not yet built) learning loop (`.planning/LEARNING-LOOP-*.md`):
capture episodes → reflect lessons → human-gated promotion → top-k retrieval, with a regression
oracle and truthfulness gates.

**Decision.** Fold the proposal into the existing loop. A "decision" is a **lesson subtype**:
the standard lesson note `{context, what, why, do-differently}` + evidence + confidence, plus one
added field `rejected[{option, reason}]` for decision provenance. No graph DB, no separate store.

**Why.** The existing design already solved the hard parts the proposal omitted (truthfulness
gating, JD-as-untrusted-text, retrieval formula, regression-oracle DoD). A separate or parallel
system duplicates maintenance, doubles context-window cost, and rebuilds vetted guardrails.
Building the grand framework before the pain is real is the project's stated #1 risk (diffusion).

**Considered and rejected.** *Replace* the learning-loop design (throws away vetted guardrails);
*parallel* second memory system (double maintenance + context bloat). A graph backend is deferred
indefinitely — if ever justified, use the repo's `graphify`/`gsd-graphify`, not Neo4j (per
CLAUDE.md: avoid a heavy graph DB unless the system already uses one).

**Holds only while** a decision fits one lesson note. If it can't, revisit.
