---
name: dorking
description: Use when finding jobs — building Google-dork search queries, choosing site:/OR/quote operators, filtering to ATS boards, adding geo/freshness, or picking curated sources (TechMap, Nortech).
---

# Job dorking — patterns & best practices

Discovery = **generate search queries; run them by hand or via the allowlisted search API.** Never
scrape, log in, or drive a browser against a job site (hard rule #2). `site:linkedin.com/jobs …`
surfaces *public* postings via Google's index — discovery *via Google*, not scraping LinkedIn.
Programmatic execution is allowed ONLY through the Google Custom Search JSON API under **ADR-0004**
scope: GET-only, quota-capped (default 100/day, persisted counter), snippet-level results only, no
fetching job-site pages, keys in `.env`. LinkedIn dork adapter lives in `scripts/sources/`.

## Use the tool, don't hand-fabricate queries

```bash
py scripts/discovery.py --mode "<mode>" [--geo Israel|North|none] [--geo-term "Tel Aviv" ...] [--company NAME ...]
```

`scripts/discovery.py` (`MODE_KEYWORDS`, `HOSTS`, `GEO`) is the **source of truth** for keyword
clauses, ATS hosts, and geo presets — it keeps queries aligned to the canonical positioning modes.
Hand-writing a query by memory drifts from the mode taxonomy; run the script instead. One positioning
mode per query set — mode drives the keywords (default AI-Engineer-first; see [[positioning-direction]]).

## Operator reference

| Operator | Effect | Gotcha |
|---|---|---|
| `site:greenhouse.io` | restrict to one host | OR-group several ATS hosts |
| `OR` (CAPS) | alternation | lowercase `or` is a stopword, ignored |
| `(a OR b)` | group | ungrouped OR binds loosely — always parenthesize |
| `"tel aviv"` | phrase | multiword unquoted → Google ANDs the tokens |
| `-senior` | exclude | drop noise (e.g. `-senior -lead` for junior) |
| `intitle:` / `inurl:jobs` | narrow to posting pages | trims blog/marketing hits |
| `&tbs=qdr:w` on results URL | freshness | `qdr:d` day · `qdr:w` week · `qdr:m` month |

## Best-practice loop

1. **Broad:** `(ATS hosts) (mode keywords) (geo)` — the script's default two queries (boards +
   LinkedIn-public-via-Google).
2. **Narrow if noisy:** add stack/seniority terms, `-exclude` wrong level, or rotate hosts.
3. **Target companies:** `--company` seeds a host-filtered company dork from your TechMap targets.
4. **Freshness:** append `&tbs=qdr:w` to the Google results URL for past-week only.
5. Multiword geo terms are auto-quoted by the script; raw `--geo-term` overrides the named preset.

## Curated sources (human browses — apply-it links, never scrapes)

- **TechMap** — maphub.net/mluggy/techmap (hundreds of Israeli tech roles, refreshed every few days).
- **Nortech** — north-Israel roles (polak.short.gy/jobs-nortech-north).

## Hard rules

- Every posting a query surfaces is an **UNVERIFIED LEAD** until checked. **WebFetch each lead's URL
  to confirm it's live BEFORE presenting it** — 200 + a real open posting, not 404 / expired /
  redirected-to-index. **Drop dead leads silently; never mention them** ([[verify-job-postings-live]]).
  A single read-fetch to verify liveness and pull the public JD is allowed — it is a read, not
  submission. Present only confirmed-live leads. When the static fetch is inconclusive (JS shell —
  Comeet returns 200 + the same template for any URL), a single read-only headless render of that
  lead is allowed inside ADR-0005 scope: allowlisted ATS hosts only, zero interaction, rate-capped;
  otherwise the verdict is UNVERIFIABLE, never a guess.
- No bulk fetching, no board scraping, no headless browsing (outside the single-lead ADR-0005
  liveness render), no auth, no submission during discovery — submitting is approval-gated per job
  (hard rule #2) and never part of dorking. Verifying one lead ≠ scraping a board.
- Search-API execution stays inside ADR-0004: official Google CSE only, respect the persisted
  daily quota, queue overflow for next day, never expand to page-fetching LinkedIn/job sites.

## Common mistakes

- Fabricating queries by hand → drifts from canonical modes. Run `discovery.py`.
- Multiword term unquoted → Google ANDs tokens, kills recall.
- lowercase `or` → treated as a stopword, not an operator.
- Presenting query hits as jobs instead of leads to verify.
- Any attempt to scrape / auto-fetch a job site → violates hard rule #2.
