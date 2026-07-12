# apply-it (public)

**It cannot lie on your CV, and it cannot submit without you — enforced by tests, not promises.**

**Version: alpha-0.1**

apply-it is a personal job-application assistant. This public snapshot ships two products from one
repo, both runnable out of the box in demo/mock mode with fictional data and zero API keys:

- **The webapp (recommended)** — a local FastAPI + React/TS/Vite kanban board and job-review UI.
- **The agent product** — a Claude Code-driven CLI/console workflow (`/apply`, `scripts/`) for
  people who want the same pipeline scripted through Claude Code directly.

This is a sanitized export of a private daily-driver repo — see "Snapshot, not mirror" below.

<!-- TODO: record a short GIF/screen-capture of the webapp Kanban board in demo mode and drop it
     here. (Left as a placeholder deliberately — no real screen capture is bundled with this
     export.) -->

## Prerequisites

- **Python 3.11+.** Commands below use Windows' `py` launcher — on macOS/Linux substitute
  `python3` (e.g. `python3 webapp/dev.py`).
- **Node.js 18+** (with `npm`) — for the webapp frontend only; the agent product needs no Node.
- **Claude Code CLI** — only for the agent product's `/apply` workflow and the opt-in
  `--live`/`cli` AI modes. Demo/mock mode needs no CLI, no API key, and no `.env`.

## Quickstart — webapp (demo mode, no keys)

```powershell
py -m pip install -r webapp/backend/requirements.txt
cd webapp/frontend; npm install; cd ../..
py webapp/dev.py
```

Open the URL it prints (`http://localhost:5173`). The board starts **empty** — mock AI mode is the
default (no key, no network call, deterministic output) and nothing is auto-loaded, so there's no
risk of a placeholder CV silently becoming your "master" for the truth audit to check against. Go
to the Profile page and paste your own master CV (stage → review diff → commit) to get going.

Want to explore with the six fictional sample jobs instead of an empty board first?

```powershell
py webapp/dev.py --demo
```

One demo job (Globex) ships with the full artifact set — analysis, tailored CV, cover letter,
truth-audit PASS — the rest sit at earlier pipeline stages, so the board shows a realistic mix.

Demo data does not mean mock-only AI: the data-root and AI-mode flags compose, so the same demo
board can run against a real model (see "`--live` / `--api` modes" below):

```powershell
py webapp/dev.py --demo --api    # demo data + real Anthropic SDK calls (costed, needs key)
py webapp/dev.py --demo --live   # demo data + your local `claude` CLI
```

The webapp is loopback-only and drafts-only by construction — 8 charter invariants (no submit
route, no mail route, loopback bind only, gated master-CV writes, drafts-only, AI keys backend-only,
no scraping, fresh per-job submit approval) are re-implemented as backend code and locked by
[`webapp/backend/tests/test_charter.py`](webapp/backend/tests/test_charter.py). See
[`webapp/README.md`](webapp/README.md) for the full layout, AI modes, and test commands.

## Quickstart — agent product (demo mode, no keys)

```powershell
py -m pip install -e ".[dev]"
py scripts/server.py
```

(`[dev]` pulls in pytest + Hypothesis so the guardrail suite below runs out of the box.)

Open the URL it prints. You'll see the Pipeline Console dashboard seeded with the same six
fictional demo jobs for a fictional persona, "Alex Doe" (`alex.doe@example.com`), across a
six-column Kanban board (Found / To Apply / Applied / In Process / Interview / Offer, plus a
collapsible Closed rail). The chat dock in the console runs a fixed command palette (`/add`,
`/analyze`, `/apply`, `/status`, `/triage`, `/render`, `/discover`, `/help`) — every command in
demo mode produces drafts against the sample data only. There is no free-text-to-shell command,
and no command in the palette ever submits or sends anything (see Guardrails below).

To use it on your own job search, copy each `profile/*.example` file to its real name —
`cv_master.md`, `preferences.yaml`, `cover_letter_voice.md` — and fill in your own truthful
details, then open the repo in Claude Code for the `/apply` product workflow.

## Architecture

Two tracks, one repo, sharing the same guardrails:

- **Product track (`/apply`)** — discover a job (or paste one), analyze it, tailor a CV from
  `profile/cv_master.md`, truth-audit the tailored CV, draft a cover letter, update the tracker.
  Every step short of the human clicking "submit" on the actual job site is automatable; the
  submit click itself never is (see Guardrails). Available through both the webapp UI and the
  Claude Code `/apply` command against the agent product.
- **Development track (`/build`)** — architect plans a slice, builder implements it test-first,
  a test-engineer expands coverage, a watchdog audits the result. Used to build and extend
  apply-it itself.

`scripts/` holds deterministic, AI-free local tooling shared by the agent product (no network calls
except the opt-in `--live` discovery path below). `.claude/agents`, `.claude/skills`,
`.claude/commands`, and `.claude/hooks` wire up the Claude Code side. `dashboard/index.html` is a
static, dependency-free page rendered from `data/jobs.json` by `scripts/build_dashboard.py`, and
served live by `scripts/server.py`. `webapp/` is the standalone FastAPI + React app described above.

## Guardrails (enforced by tests, not promises)

Every safety claim below has a real, running test in this export — click through and read them:

- **Truthfulness law.** A tailored CV may only select, reorder, and reword facts already in the
  master CV — never add or imply unsupported skills, employers, dates, or metrics. Enforced by an
  independent audit step, not the same agent/logic that wrote the CV:
  - Agent product: [`.claude/agents/truth-auditor.md`](.claude/agents/truth-auditor.md) (read-only
    fact-checker, PASS/FAIL verdict) and the re-tailor loop in
    [`.claude/skills/tailor-cv`](.claude/skills/tailor-cv). The product workflow re-tailors and
    re-audits until it passes, capped at 3 iterations, then stops and asks a human.
  - Webapp: `app/services/truth_audit.py` is fail-closed — any error, timeout, or unparseable model
    response resolves to FAIL, never PASS — and no CV/cover-letter draft can be rendered as final
    until it passes.
- **No automated submission without per-job human approval.** Application submission automation
  (including browser-driven apply flows) is blocked by default and unlocked only by a
  human-written approval marker for that one job, which expires after 24 hours and never carries
  to another job.
  - Agent product: a Claude Code `PreToolUse` hook, not a convention:
    [`.claude/hooks/no_autosubmit.py`](.claude/hooks/no_autosubmit.py), proven by
    [`tests/test_no_autosubmit.py`](tests/test_no_autosubmit.py). Sending mail is hard-blocked
    regardless of approval — the same hook refuses Gmail/SMTP send-shaped commands unconditionally.
  - Webapp: there is no submit route and no mail route at all — by construction, locked by
    `webapp/backend/tests/test_charter.py`. "Mark submitted" is a human-attested status change
    only, never an automated click.
- **No secrets or protected-path writes.** [`.claude/hooks/guardrails.py`](.claude/hooks/guardrails.py)
  blocks writes containing common secret shapes (API keys, tokens, private keys) and hard-blocks
  writes to protected paths; `profile/cv_master.md` is separately approval-gated by
  [`.claude/hooks/protect_master.py`](.claude/hooks/protect_master.py) so an agent can't silently
  rewrite your source-of-truth CV. The webapp's own master-CV write path is a two-step stage→commit
  gate re-implementing the same guarantee in backend code.
- **The local server never exposes a submit or send route.** `scripts/server.py` accepts POST only
  on a hardcoded allow-list of local control actions; there is no submit or mail route in that
  list, by construction, proven by the method-agnostic guard tests in `tests/test_server.py`. The
  webapp's FastAPI router set is the same story, proven by `test_charter.py`.
- **Loopback-only.** The webapp backend binds `127.0.0.1` only — never `0.0.0.0` — so it is never
  reachable from another machine on your network, also locked by `test_charter.py`.

Run the whole suite yourself (pytest comes from the agent quickstart's `".[dev]"` install; the
webapp suite additionally needs the webapp quickstart's backend deps):

```powershell
py -m pytest                            # agent product
py -m pytest webapp/backend/tests       # webapp (incl. charter tests)
```

## `--live` / `--api` modes

Demo/mock mode (the default for both products) never calls Claude, never calls a network API, and
never writes outside its own data root. Both products offer an explicit opt-in for real model
calls, never the default and never exercised by their test suites. Mode flags compose with the
demo data root — `py webapp/dev.py --demo --api` runs the sample board against a real model:

- Agent product: `--live` on `scripts/server.py` shells out to the Claude Code CLI headlessly and
  runs the real product agents. `--live` discovery (`scripts/sources/`) additionally needs your own
  Google Custom Search API credentials in `.env` (see `.env.example`); it only ever calls the
  official `googleapis.com/customsearch/v1` endpoint — GET-only, no scraping, no browser automation
  of job sites.
- Webapp: `--api` mode makes one real Anthropic SDK call per generation stage and needs
  `ANTHROPIC_API_KEY` in `.env` (see `.env.example`); `--live`/`cli` mode instead shells out to the
  local `claude` CLI, mirroring the agent product's approach.

## Ethics and limitations

- This tool drafts; you decide, submit, and communicate. It does not, and by design cannot, submit
  an application or send an email on its own — in either product.
- The truthfulness law is a hard constraint on generated wording, not a guarantee your CV is
  accurate — you are still responsible for what goes into your master CV in the first place.
- **Snapshot, not mirror.** This public repo is exported from a private daily-driver repo via an
  allowlist copy + secret/PII scan (`scripts/export_public.py`); it does not track the private
  repo automatically and may lag behind it. Treat it as a point-in-time release, not a live mirror.
- Tested on Windows; macOS and Linux are supported via the cross-platform hook launcher
  (`.claude/hooks/run_hook.sh`, which resolves `py` -> `python3` -> `python`) but have seen less
  real-world mileage.
- All example data in this repo — the persona "Alex Doe", the six sample jobs, and every company
  name — is fictional sample data, clearly marked as such in the tracker.
