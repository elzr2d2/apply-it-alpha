---
name: inbox-sync
description: Use when classifying a job-related email into a tracker status, matching an email to a job, or drafting a recruiter reply. Governs /inbox and inbox-sweep.
---

# Inbox sync rubric

apply-it never sends mail and never auto-mutates the tracker from an email. This skill produces
**proposals** for the human to confirm; `status.py` and Gmail send are always human-gated — see
Never below for the exhaustive list.

## Gmail tools (`mcp__claude_ai_Gmail__*`, Claude's built-in connector)

Read + draft-creation only: search/list threads, get thread, list/apply labels, create draft — no
send tool is ever granted (see Never). Detection is via ToolSearch for `mcp__claude_ai_Gmail` — a
schema hit means connected; never call a Gmail tool speculatively just to test connectivity. Never
fall back to Bash/curl/IMAP against Gmail's API, in any path.

## Classification rubric (email -> status)

Map each relevant email to exactly one status from `scripts/model.py`'s `STATUSES` — never invent a
new status word:

| Email signal | Proposed status |
|---|---|
| Recruiter replies to acknowledge / schedules a call / asks questions | `hr_contacted` |
| Interview invite (date/time, coding test, panel) | `interview` |
| Explicit rejection / "moving forward with other candidates" | `rejected` |
| Acknowledgement only / "still reviewing" / "in progress" with no next step | `waiting` |
| Offer letter / compensation discussion | `offer` |
| Ambiguous, unrelated, or spam-adjacent | propose **nothing** |
| Two or more tracker entries tie on company + role | propose **nothing** — ask which job_id |

When in doubt, propose nothing — a missed sync is recoverable, a wrong status write is not (it
corrupts the audit trail in `status_history`).

## Proposal contract

For every email that maps to a status, emit one proposal record:

```
{
  "job_id": "<jobs/<id> this email matches, from match_job.py>",
  "current_status": "<meta.json status right now>",
  "proposed_status": "<mapped status, must be in model.STATUSES>",
  "evidence_quote": "<short verbatim quote from the email that justifies the mapping>",
  "source": "gmail | human-statement",
  "command": "python scripts/status.py <job_id> <proposed_status> [--next '...' --date YYYY-MM-DD]"
}
```

Present proposals as a table; never run the `command` yourself — the human runs or approves it
(see `.claude/commands/inbox.md`).

## Matching an email to a job

Use `scripts/match_job.py` (deterministic, unit-tested) to get ranked candidate jobs from the
sender/subject/body — extract these from the specific message carrying the signal, not a whole
thread. Treat its output as candidates, not a verdict: you decide, from the full email content,
which candidate (if any) is correct. Empty, low-confidence, or tied candidates all mean propose
nothing for that email — never guess a job_id.

## Drafting replies

Draft-only, via the Gmail create-draft tool. Voice: match `profile/cover_letter_voice.md` — sound
like the candidate, not generic AI prose. Truthfulness carries over: a draft may only state things
already true of this candidate/application (per `cv_master.md`, `meta.json`, prior thread content) —
never promise availability, salary, or skills not already established. Keep replies short and
specific to the thread; no invented enthusiasm.

## Never

- Never send an email or call a send-shaped tool — none is ever granted, under any circumstance.
- Never write to `data/jobs.json` or any `meta.json` directly — status changes go through
  `scripts/status.py` only, and only after human confirmation.
- Never fabricate or guess a job match — empty, low-confidence, or tied `match_job.py` output means
  no proposal.
- Never invent a status outside `scripts/model.py`'s `STATUSES`.

## Graceful degradation

Honor `gmail_validation` from `profile/preferences.yaml` (`auto` | `manual` | `off`):

- `off`: skip receipt validation entirely — report the one-line skip notice and do not scan.
- `manual`, or `auto` with no `mcp__claude_ai_Gmail` tools found: do NOT stop. Report "Gmail not
  connected — falling back to manual confirmation," then ask the human which companies replied and
  to quote the subject line (and any status-relevant text) of each reply. Continue the scan using
  the human's statements as the email content, and mark every resulting proposal
  `source: human-statement`.
- `auto` with `mcp__claude_ai_Gmail` tools found: proceed with those tools, mark proposals
  `source: gmail`.

In every path: do not attempt an alternate path against Gmail itself (no IMAP, no raw HTTP, no
browser automation) — the only fallback is the human's own statement.
