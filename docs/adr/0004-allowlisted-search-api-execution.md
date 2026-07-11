# Discovery may execute searches through the Google CSE JSON API — and nothing else

**Status:** accepted (2026-07-05)

**Context.** Until now discovery only *assembled* dork query strings (`scripts/discovery.py`); the
human ran them in a browser (hard rule #2, `dorking` skill). El requested a LinkedIn dork adapter
that executes queries programmatically via the Google Custom Search JSON API, parses
`{Job Title} - {Company} | LinkedIn` snippet titles, and resolves company domains — reversing the
"apply-it never executes searches" invariant. COMPLIANCE-PLAN's council had deferred search-API use
(R8, 3/3) "until El allowlists a search provider"; El's 2026-07-05 request plus "change also hard
rules if needed" is that allowlisting. Playwright (CLI or MCP) was considered and rejected for this
job.

**Decision.** Programmatic search execution is permitted ONLY inside this scope:

1. **Provider allowlist = Google Custom Search JSON API.** Official endpoint
   (`https://www.googleapis.com/customsearch/v1`), GET-only. Any second provider (e.g. Brave
   Search API) requires amending this ADR.
2. **Google's index only.** Consume title/snippet/link from CSE responses. Never fetch
   `linkedin.com` (or any job-site) pages from adapter code — no scraping, no headless browsing,
   no auth, no cookies. The single human-style WebFetch liveness check per lead (dorking skill)
   is unchanged and separate.
3. **Quota-capped.** Daily counter persisted in SQLite survives restarts; default 100/day
   (free tier), configurable. On exhaustion: queue remaining searches for the next day —
   graceful degradation, never an error, never a retry storm.
4. **Secrets in `.env` only** (`GOOGLE_CSE_KEY`, `GOOGLE_CSE_CX`). Missing keys → clear actionable
   error, no partial run. Never written to tracked files (hard rule: no secrets).
5. **No submission surface.** Adapters produce leads only. Submission/mail gates
   (`no_autosubmit.py`, hard rule #2) untouched.

CLAUDE.md hard rule #2 and the `dorking` skill were amended to reference this scope.

**Why.** CSE is Google's official API over Google's own index — the API form of the already-allowed
"human runs `site:linkedin.com/jobs` in Google" pattern; no job site is touched. It returns
structured JSON (deterministic, fixture-testable, fits the `scripts/` = deterministic-no-AI rule),
and its 100/day free tier maps directly onto a persisted quota counter.

**Considered and rejected.** *Playwright against LinkedIn* — drives a browser against a job site
(hard rule #2 violation), breaches LinkedIn ToS, authwall + anti-bot make it brittle with account-ban
risk. *Playwright against Google SERP* — CAPTCHA/consent walls, unstable selectors, ToS-gray,
invisible quota; strictly worse than the official API. *Keep human-runs-queries status quo* — does
not scale to snippet parsing + domain resolution; El explicitly reversed it. *Wait for
COMPLIANCE-PLAN freeze* — R8's own revisit trigger ("El allowlists a search provider") fired; this
ADR stands alone and does not pre-empt the freeze decision.
