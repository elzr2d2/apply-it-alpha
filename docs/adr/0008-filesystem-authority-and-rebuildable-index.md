# The filesystem is the durable authority; SQLite is a rebuildable index

**Status:** proposed (2026-07-11) — written for the public-alpha plan Phase 2 (Task 2.1); becomes
accepted when the human approves it together with the Task 2.2/2.3 implementation slice.

**Context.** ADR-0006 §3 made the webapp backend a "file <-> SQLite bridge": files stay the source
of truth for tracked jobs and artifacts, while SQLite holds an indexed mirror plus net-new state
(revisions, diffs, chat, claims). That split was never written down precisely enough to answer the
questions that decide whether a user's history survives interruption, restart, and upgrade: which
state is durable, what order mutations happen in, who wins a divergence, and what happens when a
process dies between a file write and the SQLite refresh. Today `data/jobs.json`, `jobs/<id>/meta.json`,
and artifacts are written with plain `write_text` (a crash mid-write can leave truncated JSON), and
revision numbers are allocated with `MAX(rev_no)+1` (two concurrent proposals can collide). The
council-refined release plan (2026-07-11) blocks `v0.2.0-alpha.1` on fixing exactly this minimal
trust slice (Tasks 2.1–2.3) and defers rebuild/reconciliation tooling (2.4–2.5) until real
divergence is observed.

**Decision.**

1. **Durable state (the filesystem owns it, backups cover it, loss is a Critical incident):**
   - `data/jobs.json` — the tracker; the authoritative list of jobs and their statuses.
   - `jobs/<id>/meta.json` — per-job record; wins over the `jobs.json` row for the enriched
     fields it carries (`truth_audit`, positioning, `files`, `location`), matching `_enrich`.
   - `jobs/<id>/` artifacts (`jd.txt`, `cv_tailored.md`, `cover_letter.md`, `analysis.md`, …) —
     inputs and accepted documents. Applying a revision writes the artifact file; that file IS the
     durable representation of the accepted revision.
   - `profile/*` — human-owned truth sources, approval-gated as before.

2. **Derived or disposable state (SQLite and generated views; never the only home of
   user-important data):**
   - the `job` table — a mirror of `jobs.json` + `meta.json`, refreshed by `sync_jobs` from a
     stat signature of the files; deletable at any time.
   - the `revision`, `diff_cache`, and `chat_msg` tables — the *proposal workspace*. Unapplied
     revision proposals and chat history are declared **intentionally disposable** for the alpha:
     the applied revision is durable in the artifact file, its verdict is durable in
     `meta.json.truth_audit`, and everything not applied is drafts. The UI and user documentation
     must state that proposal/chat history does not survive database loss and is excluded from
     backups. If a future release decides revision history is indispensable, it gets a versioned
     file representation under `jobs/<id>/` first (plan Task 2.4+ territory) — it does not get
     promoted silently.
   - the legacy generated dashboard, diagnostics output, and any cache under the data root.

3. **Mutation ordering.** Every supported mutation follows *durable-files-first*:
   1. validate;
   2. write durable files atomically (temp file in the destination directory, flush + close,
      atomic replace) — per-job files (`meta.json`, artifacts) before the shared tracker
      (`data/jobs.json`), so a partial multi-file mutation leaves a job that is at worst
      *ahead* of the tracker, never missing its own record;
   3. refresh the SQLite mirror and commit;
   4. return.
   Mutations for the same job are serialized (per-job lock) so concurrent writers cannot
   interleave temp-replace sequences or double-allocate revision numbers.

4. **Interruption between durable write and SQLite refresh.** This is defined, expected, and
   self-healing: the files are already correct, the mirror is merely stale. `sync_jobs`'s stat
   signature (mtime/size of `jobs.json` + every `meta.json`) detects the change on the next read
   and re-upserts from files. No repair step, no prompt. The disposable tables are unaffected by
   definition. An interruption *during* a file write can no longer corrupt state because a reader
   only ever sees the previous complete file or the new complete file (atomic replace).

5. **Reconciliation winner rules.** When file and mirror disagree, the file wins — always — for
   everything in (1). SQLite content wins nothing except its own disposable tables. Automated
   reconciliation never deletes or rewrites a durable file; a conflict that cannot be resolved by
   re-reading files (e.g. two directories claiming the same job id) is reported and left for a
   human. Full integrity/reconciliation tooling is deferred (plan Tasks 2.4–2.5) until real
   divergence is observed; this ADR fixes only the winner rule so that tooling has a contract.

6. **Revision identifiers (replaces `MAX(rev_no)+1`).** A revision's stable identity is its
   database primary key (opaque, never reused); `rev_no` remains the human-facing display
   sequence and the API contract (`rev_no 0` = master baseline, `1` = first tailored draft).
   `rev_no` allocation moves inside a serialized write (per-job lock + immediate transaction),
   is enforced by the existing `UNIQUE(job_id, kind, rev_no)` constraint, and retries once on a
   constraint collision rather than overwriting. Because the tables are disposable, `rev_no`
   uniqueness at the filesystem boundary means: applying a revision overwrites the artifact
   atomically and records the verdict in `meta.json` — there is no per-revision file to collide.

7. **Format versioning (implemented by plan Task 3.1).** `data/jobs.json` and `meta.json` gain a
   format version stamp; the SQLite schema version uses `PRAGMA user_version`. Readers must fail
   loudly on a version newer than they understand — never reinterpret it as the current format.
   Version-stamp absence is read as format 1 (the current shape).

8. **Backup boundaries.** A backup is the durable file tree: `data/`, `jobs/`, `profile/` under
   the active data root. SQLite databases, caches, generated views, and diagnostics are excluded —
   they are rebuildable or disposable. Restore = put the file tree back; the app re-syncs its
   mirror on first read (and, once Task 2.4 lands, can rebuild the whole database from files).

**Why.** The filesystem-first contract is already the project's public promise (CLAUDE.md, ADR-0006)
and is what makes the app inspectable and recoverable by a non-developer: every piece of state a
user would grieve is a readable file they can copy. Declaring the proposal workspace disposable is
the smallest honest scope for alpha.1 — it makes "backup = copy these folders" true today instead
of after a revision-file format is designed, and it matches how the pipeline actually works (the
artifact file and meta verdict are what render, submit-tracking, and the tracker consume).

**Considered and rejected.** *SQLite as primary store with file export* — inverts the public
contract, makes backups opaque, and puts user-critical state behind a binary format; rejected.
*File-backed revision history now* — designing a versioned per-revision file format is real work
with no alpha.1 user need (participants review and apply drafts in one sitting); deferred, not
refused, with the promotion rule in (2). *UUID-only revision identity* — would break the
`rev_no`-based API/UI contract (`rev0 -> latest` diffs) for zero user benefit; instead identity
stays opaque (primary key) and `rev_no` becomes safely allocated. *Dual-write with two-phase
commit between files and SQLite* — massive complexity to protect a mirror that is legal to lose;
the stat-signature resync already heals it.
