# Memory advises; it never moves a graded deterministic output

**Status:** accepted

**Context.** Decision memory captures pipeline decisions, including positioning-mode picks. The
positioning selector (`scripts/positioning.py::select_positioning_mode`) is deterministic,
unit-tested, and graded by El's independent labels (`tests/oracle/labels.json`). If memory learned
"mode X keeps landing interviews" and biased that selector, it would optimise the very metric its
own oracle scores — reward-hacking, with El's hand-written labels as collateral.

**Decision.** A firewall. Memory **captures** positioning outcomes and **advises judgment agents**
(job-analyst, cv-tailor). Memory **never** alters the output of a graded deterministic component.
Learning improves behaviour/reasoning; it never edits the test.

**Enforced, not just intended.** The learning regression harness must include a guardrail test:
memory state cannot change `select_positioning_mode` output. Acceptance check — El can diff the
selector's output with memory on vs off and see **zero change**.

**Why.** Reward-hacking is the learning loop's #1 named risk and the positioning DoD forbids
weakening a label or moving an assertion to go green. Feeding mutable memory into a deterministic
tested selector also makes its output non-deterministic and its oracle flaky.

**Considered and rejected.** *Memory tunes the selector* (reward-hacking by construction — vetoed);
*exclude positioning from memory entirely* (throws away the highest-value signal, positioning →
interview).
