# ADR-0006 — Local web app stack: FastAPI + SQLite + React/Vite

- **Status:** Accepted (POC / demo build)
- **Date:** 2026-07-09
- **Supersedes (one line only):** `.planning/DASHBOARD-PLAN.md:33` — "Server runtime = Python
  stdlib, no Node." Everything else in the frozen dashboard/UI contracts is carried forward.
- **Context source:** `.planning/quick/20260709-local-webapp-design/PLAN.md`

## Decision

Build a local-first web app that replaces the stdlib `http.server` "Pipeline Console" +
regenerated static `dashboard/index.html` with:

- **Backend:** FastAPI (ASGI, uvicorn), bound to `127.0.0.1` only, SQLite (WAL) as an indexed
  cache + home for net-new state (revisions, diffs, chat, scores). The on-disk filesystem
  (`data/jobs.json`, `jobs/<id>/*`, `profile/*`) stays the source of truth; `store.py` bridges
  file ↔ db. For this POC the data root defaults to `demo/` (PII-free sample pack) via the
  `APPLYIT_DATA_ROOT` env var, so nothing touches real profile/tracker data.
- **Frontend:** React + TypeScript + Vite, plain CSS with the ported Pipeline Console token
  system, dnd-kit for the board. Diffs are computed server-side (Python `difflib`) and shipped
  as structured JSON to a dumb `<DiffView>`.

## The 8 non-negotiable invariants (re-implemented as backend code + `tests/webapp/test_charter.py`)

The repo's PreToolUse hooks (`no_autosubmit.py`, `guardrails.py`, `protect_master.py`) only fire on
Bash + Write/Edit **inside Claude Code**. They do **not** fire on an out-of-band FastAPI process.
Therefore each guardrail is re-implemented as a backend invariant with a charter test:

1. **No submit route exists** — no endpoint POSTs an application to a board or drives a browser.
   "Mark as submitted" only records a human-attested status change.
2. **No mail route exists** — no SMTP/Gmail-send path. Email is draft-only. No override.
3. **Loopback bind only** — uvicorn binds `127.0.0.1`; CORS locked to the Vite dev origin.
4. **Master CV is gated** — writes to `profile/cv_master.md` go through stage → commit
   (`{confirmed: true}` required); commit only.
5. **All drafts are drafts** — tailored CV / cover / personal letter stay `draft` until a human
   review action flips them; render refuses unless `truth_audit == PASS`.
6. **AI calls are backend-only** — the browser never holds a model key; agent runs are
   backend-initiated, streamed over SSE. (POC default: deterministic mock runner; `--live` seam
   shells `claude -p` exactly like `server.py:subprocess_runner`.)
7. **No scraping** — no JD fetch/scrape endpoint; JD text is human-pasted into intake.
8. **Submission gate carries over** — any future automation requires a fresh (<24h) job-specific
   `APPROVED_FOR_SUBMIT.json` (reuse `approve_submit.py`). Default path is manual.

These 8 are the acceptance gate. Watchdog audits against them every stage.

## Consequences

- Reverses a single frozen line; the human committed to the build (this task). If declined later,
  fall back to enriching the stdlib server.
- Dual source of truth (files + sqlite) during transition — accepted debt, mitigated by `store.py`
  + tests. Revisit "sqlite as sole truth" only after the app is trusted.
- The legacy stdlib `scripts/server.py` stays available until cutover (Stage 8).
