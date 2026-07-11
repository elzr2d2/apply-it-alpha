# CLAUDE.md

Startup guidance for Claude Code in this repository. Keep this file as a compact router; load
skills, docs, and scripts only when the task needs them.

# apply-it-public project guide

apply-it is a personal job-application assistant, shipped here as two products from one repo: a
local **webapp** (FastAPI + React/TS/Vite) and the original **agent product** (Claude Code CLI +
`scripts/`). Agents analyze, tailor, audit, draft, and maintain the local tooling. The human finds
jobs, decides, submits applications, and sends mail — in both products.

This is the public, sanitized snapshot of a private daily-driver repo (see README "Snapshot, not
mirror"). Demo/mock mode is the default for both products — the shipped `webapp/data/` (empty by
default, or `--demo` for the sample pack), `data/jobs.json`, `profile/`, and `jobs/` artifacts are
all fictional sample data.

## Hard rules

1. **Truthfulness law.** Application materials may only select, reorder, and reword facts already in
   the master CV. Never add or imply unsupported skills, tools, employers, dates, metrics,
   titles, or experience levels. A truth audit must pass before a tailored CV is final — enforced
   independently in each product (see README Guardrails).
2. **Human-approval-gated submission.** Automated submission of a job application — including automated
   browser apply flows — is permitted ONLY after the human reviews and approves that job's final
   tailored output (CV, cover letter, and every form answer). No explicit per-application approval →
   no submit; approval for one job never carries to another. Scraping or browser-driving job sites
   and sending Gmail remain human-only. Programmatic discovery through allowlisted official search
   APIs (currently Google Custom Search JSON API — GET-only, quota-capped, snippet-level; scope in
   `docs/adr/0004-allowlisted-search-api-execution.md`) is permitted and never touches job sites
   directly. The truthfulness law still governs all submitted content — never fabricate or pad a
   form answer to complete a submission.
3. **Protected and sensitive data.** Treat `.env`, `profile/`, `data/jobs.json`, `jobs/` artifacts,
   and `webapp/data/` as sensitive local data. The master CV is human-owned and approval-gated
   (hook in the agent product, stage→commit gate in the webapp backend). Do not write secrets to
   tracked files.
4. **Realism over comfort.** Match scores, verdicts, audits, and skip calls must be direct. Do not
   inflate fit or soften bad news to make an application feel better.
5. **Ask before hard-to-undo actions.** Deletes, bulk rewrites, history edits, force pushes, and
   protected-path changes need explicit human approval.

## Webapp charter invariants

The webapp (`webapp/`) re-implements 8 charter invariants as backend code, locked by
`webapp/backend/tests/test_charter.py`: no submit route, no mail route, loopback (`127.0.0.1`)
bind only, gated master-CV writes, drafts-only output, AI keys stay backend-only (never returned
by any endpoint), no scraping, and fresh per-job submit approval (a human-attested status change,
never an automated click). Treat these tests like guardrails — never weaken or skip them.

AI modes (`APPLYIT_AI_MODE` or a run flag): `mock` (default; deterministic, no key, no network —
the demo/test path), `api` (Anthropic SDK, needs `ANTHROPIC_API_KEY`, spends real money; model via
`APPLYIT_AI_MODEL`), `cli` (shells out to the local `claude` CLI). The truth audit is fail-closed:
any error, timeout, or unparseable model response resolves to FAIL, never PASS.

## Repository map

- Webapp: `webapp/backend/app/` (FastAPI app, SQLite bridge, guards, diffing, scoring, pipeline;
  routers under `routers/`), `webapp/frontend/src/` (typed client, pages, components),
  `webapp/dev.py` (runs both halves), `webapp/README.md` (full quickstart, AI modes, layout).
  Data root defaults to an empty, gitignored `webapp/data/`; `--demo` points it at the bundled
  `demo/` sample pack instead.
- Profile inputs (agent product): `profile/cv_master.md`, `profile/preferences.yaml`,
  `profile/cover_letter_voice.md` — start from the `.example` files under `profile/` and fill in
  your own truthful details.
- Per-job artifacts (agent product): `jobs/<id>/jd.txt`, `analysis.md`, `cv_tailored.md`,
  `cover_letter.md`, `meta.json`.
- Tracker and dashboard (agent product): `data/jobs.json` is the source of truth;
  `dashboard/index.html` is generated from it, including the Kanban board and chat dock.
- Deterministic tools: `scripts/` contains local Python utilities with no AI calls and no
  submission side effects, used by the agent product (and vendored byte-identically into
  `webapp/backend/app/vendor/` for the webapp's own use, so the webapp never imports from
  `scripts/` at runtime).
- Search substrate: `scripts/sources/` — allowlisted search adapters (linkedin_dork, greenhouse,
  comeet), registry, parse, http client. Only used in `--live` mode with your own `.env`.
- Claude runtime: `.claude/agents/`, `.claude/skills/`, `.claude/commands/`, `.claude/hooks/`.

Job IDs use `YYYY-MM-DD__company-slug__role-slug`. Statuses are:
`found -> to_apply -> applied -> waiting -> hr_contacted -> interview -> offer`, with branches
`rejected`, `follow_up_needed`, and `skipped`.

## Workflow router

Use the relevant skill before detailed work:

- Safety: `guardrails`.
- Product application flow: `workflows`, then `analyze-job`, `tailor-cv`, `write-cover-letter`,
  `manage-tracker`, `inbox-sync`, or `dorking` as needed.
- Development flow: `workflows`, `agent-loops`, `testing`, `engineering-best-practices`,
  `solid-clean-code`, and stack-specific skills.
- Commands, script signatures, hook behavior, and test commands: `repo-ops`.
- Context cost and handoff discipline: `context-hygiene`, `token-guard`, `context-and-memory`.
- Performance notes from prior runs: `performance-analytics` and `memory/performance.md`.

Product track (`/apply`): discover only when no concrete company/JD exists; scaffold; analyze;
stop on `skip`; tailor CV; truth-audit and re-tailor until pass; review CV; draft cover letter;
review letter; update tracker; report file paths. Review loops cap at 3 iterations. Usable through
either the webapp UI or the Claude Code `/apply` command against the agent product.

Development track (`/build`): architect plans; builder implements one verifiable slice; runner handles
mechanical work; test-engineer expands tests; watchdog audits. Ralph loop caps at 3 iterations per
subtask, then escalates.

Performance loop: after meaningful evaluator or human-decision episodes are logged, run
`python scripts/performance_analytics.py --print`. The generated `memory/performance.md` is
injected at session start when present and should steer which lessons/failure details agents
consult. It is a decision aid only; guardrails, tests, audits, and explicit human approval remain
authoritative.

## Hooks and local commands

`.claude/settings.json` is the source of truth for Claude hooks. Hooks run through
`.claude/hooks/run_hook.sh`, a POSIX shim that resolves `py` -> `python3` -> `python` on
whichever interpreter is present, so hooks fire the same way on Windows (Git Bash), macOS, and
Linux. `protect_master.py` approval-gates writes to `profile/cv_master.md`; `guardrails.py`
hard-blocks protected-path and secret writes; `no_autosubmit.py` approval-gates application
submission automation (allows only jobs with a fresh `jobs/<id>/APPROVED_FOR_SUBMIT.json` marker
written via `scripts/approve_submit.py` after human confirm; mail send stays hard-blocked);
`rebuild_dashboard.py` rebuilds the dashboard after tracker/meta writes; `capture_episode.py`
appends learning-loop provenance. These hooks apply to the agent product; the webapp is an
out-of-band FastAPI process and re-implements the equivalent invariants as backend code + tests
instead (see "Webapp charter invariants" above).

Common verification (use `py` on Windows, `python3`/`python` elsewhere — see `repo-ops`):

```bash
pip install -r webapp/backend/requirements.txt   # webapp backend deps (one-time)
cd webapp/frontend && npm install && cd ../..    # webapp frontend deps (one-time)
py webapp/dev.py                                 # webapp: backend :8000 + Vite :5173
py webapp/dev.py --demo                          # webapp with the 6 sample jobs

python -m pip install -e ".[dev]"   # agent product one-time setup (Python 3.11+)
python -m pytest                    # agent product full suite
python -m pytest tests/test_status_cli.py::test_name   # single test
python scripts/build_dashboard.py
py -m pytest webapp/backend/tests   # webapp suite incl. charter tests
```

Load `repo-ops` for exact script signatures.

## Memory

The learning loop records episodes in `memory/episodes.jsonl` with canonical shape
`{ts, stage, input_ref, signal, pass, detail, run_id}`. See `memory/README.md` for the schema and
the `performance.md` decision aid it feeds.

When the human makes a significant decision, log one episode:

```bash
python scripts/episodes.py --stage decision --signal human --pass --detail "<decision + why; rejected alternatives>" --run-id <topic-slug>
```

Do not log minor naming, formatting, or phrasing preferences.
