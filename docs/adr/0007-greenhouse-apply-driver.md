# Greenhouse auto-submit apply driver — a scripts-side lane, approval-gated and fail-closed

**Status:** accepted (2026-07-11)

**Context.** ADR-0005 authorized a read-only headless-render lane for *liveness verification* and
explicitly drew the line there: §2 "no clicks, no form fills", §5 "No submission surface … automated
browser *apply* flows remain separately approval-gated per job", and under *Considered and rejected*:
"Full browser-apply automation — out of scope here … belongs to its own freeze decision." That
decision is this ADR. The human has requested a driver that fills a Greenhouse application from the
job's tailored artifacts and — behind an explicit flag plus a fresh per-job approval — clicks the
final Submit. CLAUDE.md hard rule 2 already permits automated submission *only* after per-job human
approval; this ADR authorizes the mechanism and pins its fail-closed shape. The webapp charter
(ADR-0006) forbids a submit route in the FastAPI backend, so this lane is scripts/CLI-only.

**Decision.** A headless-browser *apply* lane is permitted ONLY inside this scope:

1. **Scope = one already-analyzed Greenhouse job.** Greenhouse hosts only (reuse the
   `liveness._host_matches` allowlist style). `linkedin.com`/`google.com` stay in the
   config-immune `RENDER_DENYLIST`. A non-Greenhouse or denylisted host → hard refuse before any
   browser is built. Never discovery, never search (those stay ADR-0004), never liveness
   (that stays ADR-0005 — separate render-cap counter, not reused here).

2. **Answers are file-traced, never invented (TRUTHFULNESS LAW).** Every form value comes from a
   human-owned `jobs/<id>/apply_answers.json`, where each field carries a `source` naming an existing
   file (`cv_tailored.md`, `cover_letter.md`, `meta.json`, `profile/…`) or the literal `"human"` for
   identity fields sourced from `profile/preferences.yaml`. The driver **proposes** this file —
   pre-filling each field with a source-traced suggestion — then stops; the human reviews, adjusts,
   and approves before anything submits. The driver never writes a *value* it cannot trace to a file,
   and a dangling `source` path is a hard stop. This file is human-owned by convention (driver reads
   it as input); it is **not** hook-protected.

3. **Fail-closed on unmapped required fields.** The driver scrapes the rendered form for `required`
   inputs and computes `required_form_fields − mapped_fields`. Any non-empty difference → hard stop,
   exit nonzero, report the unmapped keys. Never pad, guess, or synthesize an answer to complete a
   submission (CLAUDE.md rule 2). A missing upload file (resume/cover letter) is likewise a hard stop.

4. **Approval is self-describing (`expires_at` at write time).** `scripts/approve_submit.py` stamps
   the marker with `expires_at = approved_at + 24h` at the moment the human confirms. Both defense
   layers — the `no_autosubmit.py` hook (defense #1, blocks the shell command) and the driver's own
   in-code re-check (defense #2) — then only *read* `now < expires_at`; neither recomputes a TTL. A
   marker with a missing or unparseable `expires_at` reads as **expired** (fail-closed, same posture
   as the truth audit); a naive-timezone `expires_at` is normalized to UTC before comparison
   (legacy-writer tolerance), since `approve_submit.py` is the sole writer and always stamps a
   tz-aware `now + 24h`. `approved_at`/`approved_by` are retained for audit.
   Rationale: this removes the duplicated-TTL drift risk entirely rather than papering over it — there
   is no TTL constant in either reader to keep in sync. A shared fixture-table test still pins both
   readers to identical valid/expired verdicts on edge inputs (naive-tz, exactly-24h, 24h+1s,
   malformed JSON, missing field).

5. **`--submit` gates the final click; approval gates everything.** Default run (no `--submit`):
   fill all fields, upload files, screenshot the completed pre-submit form under `jobs/<id>/`, and
   STOP before the Submit button — the human is the last actor. `--submit` additionally clicks final
   Submit, and ONLY when the fresh-approval re-check (§4) also passes. The submit click is the single
   irreversible action in the codebase; it is reachable only past both gates, and in tests only
   through an injected fake browser (see §7).

6. **No double-apply, ever.** On a successful submit the driver (a) writes a persistent
   `jobs/<id>/SUBMITTED.json` record and (b) auto-revokes `APPROVED_FOR_SUBMIT.json`. The driver
   refuses to submit any job that already carries a `SUBMITTED.json`, **regardless of a fresh
   approval marker**, unless the human passes an explicit force flag. This guards against re-applying
   to the same posting after a later, unrelated re-approval — a gap the 24h TTL alone does not close.

7. **Injectable browser seam; no real submission in tests.** The renderer/driver takes a `browser=`
   injection seam (mirroring `liveness.py`'s `render=` + lazy Playwright import + `PlaywrightUnavailable`).
   The whole suite runs without Playwright and never launches a real browser or touches the network; a
   module-level sentinel asserts the real builder is never called. No test can fire a live submit.

8. **Guarded by the existing submit hook.** The driver's invocation is a submit-shaped Bash command
   (`greenhouse` + `apply` intent) already matched `approvable=True` by `no_autosubmit.py`, so an
   out-of-approval invocation is blocked at the shell layer independently of the in-code check. The
   hook stays scripts/CLI-scoped; this lane adds no route to the FastAPI backend (ADR-0006 intact).

CLAUDE.md hard rule 2 is amended to reference this scope. Implementation is a `/build` sequence
(S0–S7); this ADR only authorizes the lane.

**Why.** This is the API-shaped form of what the human is already permitted to do — open the posting
and submit an application they wrote and approved. Every value is traced to a human-authored file; the
human approves both the answers and (per job, freshly) the submission; the final click is flag-gated,
approval-gated, double-apply-guarded, and — in every automated test — physically unable to reach a
real browser. A field-mapping bug can at worst stop (unmapped required field) or produce a review
screenshot for the human; it cannot silently submit fabricated content.

**Considered and rejected.**
- *All ATS platforms at once* — rejected: each ATS is a bespoke, fragile driver (anti-bot, captcha,
  per-site DOM); "all" cannot include LinkedIn (permanently excluded). Prove one (Greenhouse)
  end-to-end first; a second driver must earn its keep.
- *Auto-generate `apply_answers.json` values without human review* — rejected: violates the
  truthfulness law's spirit even when each value is file-traced; the human must be the approver of the
  final answer set. Driver proposes, human disposes.
- *Duplicate the 24h TTL logic in the driver with only a constant-parity test* — rejected (LLM-council):
  pins the number, not the comparison/fail-closed logic; false assurance on a guardrail. Superseded by
  the `expires_at`-at-write-time model (§4), which deletes the duplicated policy rather than testing
  around it.
- *Put the shared TTL logic in a module imported by the hook* — rejected: the hook runs as a `py`
  subprocess with `sys.path[0] = .claude/hooks/`, so a shared import would require a `sys.path`
  bootstrap inside defense #1 and a new ImportError failure mode in a security hook. The `expires_at`
  model avoids touching the hook's import path at all.
- *Backend/webapp submit route* — rejected: ADR-0006 charter forbids it; `test_charter.py` enforces.
