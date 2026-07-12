# apply-it web app (POC)

A local-first web app that replaces the stdlib "Pipeline Console" + static dashboard with a typed
FastAPI backend and a React/TS/Vite frontend. Designed in
`.planning/quick/20260709-local-webapp-design/PLAN.md`; decision recorded in
`docs/adr/ADR-0006-webapp-stack.md`.

**Loopback-only, drafts-only, no submit, no mail** — the 8 charter invariants (ADR-0006 §2) are
re-implemented as backend code and locked by `webapp/backend/tests/test_charter.py`.

## Quickstart (fresh start — no config, mock mode, no key)

```powershell
# 1. backend deps: py -m pip install -r webapp/backend/requirements.txt
#    (fastapi, uvicorn, pydantic, python-docx, fpdf2, pyyaml — the backend is self-contained,
#    it does not import from the repo's scripts/ dir). Frontend deps:
cd webapp/frontend; npm install; cd ../..

# 2. one command starts both (backend :8000 + Vite :5173)
py webapp/dev.py
#   → open http://localhost:5173
```

Or run the two halves yourself:

```powershell
py webapp/backend/run.py --port 8000      # FastAPI, 127.0.0.1 only
cd webapp/frontend; npm run dev            # Vite dev server, proxies /api → :8000
```

No `.env`, no API key, and no ambient config are required for this to work: the first boot
auto-creates an empty, gitignored `webapp/data/` root (`data/jobs.json` = `[]`, plus empty
`jobs/` and `profile/` dirs) and runs in the free deterministic `mock` AI mode by default. The
board starts empty — **paste your master CV on the Profile page** (stage → review diff → commit)
to get going; nothing is auto-loaded from a template, so there is no risk of a placeholder CV
silently becoming your "master" for the truth audit to check against.

**Demo data (opt-in).** To explore with the 6 sample jobs instead of an empty board, pass
`--demo` (equivalent to `APPLYIT_DATA_ROOT=demo`, flag wins over any ambient env value):

```powershell
py webapp/dev.py --demo
# or: py webapp/backend/run.py --demo
```

Status drags and other writes in demo mode mutate the checked-in `demo/` sample pack directly;
run `git checkout demo/` to reset it back to its original contents.

Demo data composes with the AI-mode flags below: `py webapp/dev.py --demo --api` (real Anthropic
SDK calls, needs `ANTHROPIC_API_KEY`) or `py webapp/dev.py --demo --live` (local `claude` CLI)
run the same sample board against a real model instead of the mock.

**Real data root (opt-in, confirmed).** To run the webapp against the repo's REAL
`profile/` + `data/jobs.json` + `jobs/` tree (equivalent to `APPLYIT_DATA_ROOT=.`), pass
`--real`. This is personal data — the webapp's master-CV save flow then writes the real
`profile/cv_master.md` — so `dev.py` asks you to type `real` to confirm before starting
(this typed confirmation is the human sign-off CLAUDE.md requires); `--demo` and `--real`
are mutually exclusive:

```powershell
py webapp/dev.py --real
# or, non-interactive (the flag itself is the sign-off): py webapp/backend/run.py --real
```

## Running the backend

Install the backend's own pinned deps once (it does not require installing the whole repo's
`pyproject.toml`):

```powershell
pip install -r webapp/backend/requirements.txt
```

Start it directly — `py webapp/dev.py` (above) does this for you alongside the Vite dev server:

```powershell
py webapp/backend/run.py [--port 8000] [--api | --live]
```

There are exactly three AI modes, selected by flag or by `APPLYIT_AI_MODE` (`mock` is always the
default — no flag, no env var, and no API key needed to run the demo):

| Mode | Select with | What it does | Cost |
|---|---|---|---|
| `mock` (default) | nothing, or `APPLYIT_AI_MODE=mock` | deterministic select/reorder/subset logic, no model call — the CI/demo path | free |
| `api` | `--api`, or `APPLYIT_AI_MODE=api` | one real Anthropic SDK call per generation stage, via `app/services/ai.py` (text-only, no `tools=`/function-calling — ever); requires `ANTHROPIC_API_KEY` in the environment; model id defaults to `claude-opus-4-8`, override with `APPLYIT_AI_MODEL` | **spends real money** |
| `cli` | `--live`, or `APPLYIT_AI_MODE=cli` | shells out to the Claude Code CLI headless (`claude -p "<prompt>"`), mirroring `scripts/server.py`'s `subprocess_runner` | costed by your Claude Code CLI usage |

`GET /api/health` always reports the mode actually in effect —
`{"status", "data_root", "mode", "has_key", "live"}`. `has_key` is a plain boolean presence check
only; the raw `ANTHROPIC_API_KEY` value is never returned by any endpoint, never logged, and never
appears in `/openapi.json` — this is a permanent charter guarantee enforced by
`webapp/backend/tests/test_charter.py`.

Regardless of mode, the backend only ever produces **drafts**: it never submits an application,
drives a browser, or sends mail (see the 8 charter invariants above), and no CV/cover-letter draft
can be rendered or treated as final unless it first passes the fail-closed truth-audit
(`app/services/truth_audit.py`) — any error, timeout, or unparseable model response resolves to
FAIL, never PASS.

## What works in the demo

- **Board** — kanban with 10 derived columns, doc-readiness chips, drag to change status
  (optimistic, reverts on failure).
- **Review page** (`#/job/<id>`) — match/CV-coverage/company scores, matches & gaps, tailored-CV
  preview, master→tailored **diff**, per-claim **evidence** vs the master CV, truth-audit badge.
- **Adjust chat** — a natural-language request produces a *proposed* revision + diff; it only
  reorders wording already in the draft (audited PASS), and is never auto-applied.
- **Intake** — heuristic NL → structured filter, suggest over known leads, create a job from a
  pasted JD, and a read-only Google dork-query builder. No scraping.
- **Profile** — read preferences/voice/master CV; two-step gated master-CV replace (stage→commit).
- **Final actions** — open the official URL, save-for-later, cancel, human-attested
  "mark submitted", and render (refused unless truth audit == PASS).

## Tests

```powershell
py -m pip install pytest               # once — test-only dep, kept out of requirements.txt
py -m pytest webapp/backend/tests      # charter + route + diff + adjust + ai/audit + extraction smoke
```

## Extract to a standalone sibling

A future extraction (e.g. `apply-it-alpha-0.1`, the actual clean/allowlist-scanned export is a
separate slice, S6 — see `scripts/export_public.py`) would need to ship `webapp/` + `demo/` +
`webapp/backend/requirements.txt`.

The backend's own code is self-contained for this purpose: `webapp/backend/app/vendor/` holds
byte-identical copies of the `scripts/` modules it depends on (`positioning.py`, `discovery.py`,
`render.py` — kept in sync and checked by `webapp/backend/tests/test_vendor_sync.py`), so importing
`app.*` never reaches into the parent repo's `scripts/` directory at runtime.

The earlier extraction-coupling concern here is now resolved: `app/config.py`'s `data_root()`
defaults to `<repo>/webapp/data` (auto-created empty on boot, resolved from `REPO_ROOT`
— `config.py` `parents[3]`, app → backend → webapp → repo root), which is a path *inside* the
`webapp/` tree an extraction already ships, not a dependency on `demo/` living anywhere in
particular. `APPLYIT_DATA_ROOT` (and `--demo`) remain available as an *optional* override — to
point at the bundled `demo/` sample pack, or at any other conforming root — but nothing about a
standalone extraction booting and working requires setting it.

## Layout

- `backend/app/` — FastAPI app (`main.py`), SQLite bridge (`services/store.py`), guards, diffing,
  scoring, pipeline; routers under `routers/`.
- `frontend/src/` — `api.ts` (typed client), `types.ts`, `contracts.ts`, `styles/` (ported
  Pipeline Console tokens), `components/`, `pages/`.
