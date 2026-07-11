# Liveness verification may render a lead's page headlessly — read-only, ATS domains only

**Status:** accepted (2026-07-05)

**Context.** The dorking skill requires every lead to be liveness-verified before it is presented
(WebFetch, 200 + real open posting). That check is meaningless on JS-rendered ATS pages: on
2026-07-05 Comeet was shown to return 200 + the identical JS template shell for **any** URL,
including fabricated ones (episode `discovery-widen-2026-07-05` FAIL; memory
`verify-job-postings-live`). Static fetch therefore cannot distinguish a live Comeet posting from a
dead or invented one, and the same failure mode applies to any client-rendered ATS. Comeet is a
first-class source (`scripts/sources/comeet`), so this gap silently breaks the "present only
confirmed-live leads" rule. Playwright (headless Chromium render) was proposed this session as a
scoped fix; El approved the scoped proposal ("proceed", 2026-07-05 session). ADR-0004 rejected
Playwright *for search execution* and explicitly left the per-lead liveness check "unchanged and
separate" — this ADR governs that separate lane.

**Decision.** Headless browser use is permitted ONLY inside this scope:

1. **Purpose = liveness verification of a single already-discovered lead.** Escalation ladder:
   static WebFetch first; headless render only when the static result is inconclusive
   (JS shell, empty body, client-side redirect). Never the default path, never discovery,
   never search execution (that lane stays governed by ADR-0004).
2. **Read-only, zero interaction.** Navigate the lead URL, wait for render, read DOM
   text/title (optional screenshot for the human). No clicks, no form fills, no scrolling
   loops to harvest listings, no auth, no login-wall bypass, no cookie persistence between
   runs. One render per lead per check.
3. **ATS domain allowlist.** Config-driven allowlist of ATS hosts (initially Comeet and
   Greenhouse hosts already used by `scripts/sources/`). `linkedin.com` and `google.com` are
   permanently excluded and cannot be added by config. A non-allowlisted host → fall back to
   static-check verdict `UNVERIFIABLE`, never render.
4. **Rate-limited.** Persisted daily render counter (SQLite, same pattern as the ADR-0004 quota
   counter), default 30/day, courtesy delay ≥2s between renders. On exhaustion: remaining leads
   are reported `UNVERIFIED` — graceful degradation, never a retry storm.
5. **No submission surface.** The renderer produces a DEAD/LIVE/UNVERIFIABLE verdict (plus
   extracted public JD text, which is a read). Submission and mail gates (`no_autosubmit.py`,
   hard rule #2) are untouched; automated browser *apply* flows remain separately approval-gated
   per job. Implementation must be guarded by a hook in the `no_autosubmit.py` pattern so
   Playwright invocations outside this scope are blocked, not trusted.

CLAUDE.md hard rule #2 and the `dorking` skill are amended to reference this scope.
Implementation (renderer script, hook guard, allowlist config, tests) is a `/build` slice; this
ADR only authorizes the lane.

**Why.** The check is the API-shaped form of what the human is already allowed (and required) to
do: open the lead in a browser and see whether the posting is really there. Rendering executes the
page's own JS — no ToS-sensitive automation beyond what any browser visit performs — and it is the
only way to get a truthful verdict from client-rendered ATS pages. A wrong LIVE verdict wastes a
tailoring cycle; a wrong DEAD verdict silently drops a real job; both were happening.

**Considered and rejected.** *Keep WebFetch-only* — demonstrably blind on Comeet; verdicts were
"meaningless" (episode 2026-07-05), so the existing hard rule was unfulfillable for a first-class
source. *Comeet JSON/API endpoints instead of rendering* — worth trying inside the implementation
slice as a cheaper first probe, but undocumented and per-company; cannot be the guaranteed path.
*Playwright for LinkedIn or discovery* — already rejected in ADR-0004 (ToS, authwall, anti-bot,
account-ban risk); this ADR's permanent LinkedIn exclusion keeps that closed. *Full browser-apply
automation* — out of scope here; belongs to COMPLIANCE-PLAN's Guided Apply and its own freeze
decision, which this ADR does not pre-empt.
