#!/usr/bin/env python3
"""PreToolUse (Bash): approval-gate job-application submission automation.

Policy (CLAUDE.md hard rule 2): automated submission of a job application is permitted ONLY after
the human reviews that job's final tailored output (CV, cover letter, every form answer) and
explicitly approves it. Approval is recorded per job as jobs/<job-id>/APPROVED_FOR_SUBMIT.json —
written at human confirm-time via `py scripts/approve_submit.py <job-id> --confirmed`. The marker
is self-describing: it stamps its own `expires_at` at write time, and this hook only checks
`now < expires_at` — it never recomputes a TTL. A missing/unparseable/naive-without-fallback
`expires_at` reads as EXPIRED (fail-closed). Approval never carries to another job.

A submit-shaped command is allowed only when it references an approved, unexpired job (the job id
or the job URL appears in the command text). Everything else blocks (exit 2). Conservative: the
submit patterns target automation/network calls that ALSO carry a submit/apply intent, so ordinary
curl/network use and legitimate (non-submit) browser tests are not blocked.

Gmail/SMTP send stays HARD-BLOCKED regardless of approvals — sending mail remains human-only.
The primary no-send guarantee for inbox-scanner is the draft-only Gmail MCP server plus the
agent's tool allow-list (no send tool granted, ever) — this hook does NOT see MCP tool calls at
all, only shell run via Bash. The Gmail patterns below are defense-in-depth for a shell fallback
only (e.g. if something tried to hit the Gmail API directly instead of via MCP). They are written
to match SEND-shaped calls specifically and to leave draft/search/list calls alone.
"""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

# Repo root (hook lives at .claude/hooks/no_autosubmit.py). Tests monkeypatch this.
ROOT = Path(__file__).resolve().parents[2]

APPROVAL_FILENAME = "APPROVED_FOR_SUBMIT.json"
# For error-message text only. Freshness is NEVER computed from this — it is read from each
# marker's own `expires_at` (stamped by scripts/approve_submit.py at write time). Kept here so
# operator-facing messages can state the window; tests/test_approval_parity.py pins this to
# approve_submit.APPROVAL_TTL_HOURS so the two constants cannot silently diverge.
APPROVAL_TTL_HOURS = 24

# A submit/apply intent signal (job-application context).
INTENT = r"(?:apply|application|submit|candidat|vacanc|career|job[\s_-]?board)"
BOARDS = r"(?:drushim|linkedin|comeet|greenhouse|lever|workday|indeed)"

# All patterns are case-insensitive. Each requires automation/network AND submit intent so the
# guardrail fires on "submitting", not on any browser or curl usage.
# approvable=True → allowed when the command references a job with a fresh approval marker.
# approvable=False → always blocked (mail send is human-only, no approval can unlock it).
PATTERNS = [
    (rf"(?i)\b(?:playwright|selenium|puppeteer|webdriver)\b.*{INTENT}",
     "browser automation against an apply/submit flow", True),
    (rf"(?i)\bcurl\b.*(?:-X|--request)\s*(?:POST|PUT)\b.*{INTENT}",
     "curl POST/PUT to an apply/submit endpoint", True),
    (rf"(?i)\b(?:requests|httpx|urllib|fetch)\b.*\.(?:post|put)\b.*{INTENT}",
     "HTTP POST to an apply/submit endpoint", True),
    (rf"(?i){BOARDS}.*{INTENT}",
     "job-board submit", True),
    # Gmail SEND-shaped shell (defense-in-depth only; see docstring). Deliberately narrow: matches
    # "gmail ... send" / "messages().send" / a bare "--send" flag / raw SMTP send, but NOT
    # draft/create-draft/search/list/get calls.
    (r"(?i)\bgmail\w*(?:(?!\bdraft\b).)*\bsend\b",
     "Gmail send-shaped call", False),
    (r"(?i)\bmessages(?:\(\))?\.send\b",
     "Gmail API messages.send call", False),
    (r"(?i)(?:gmail|mail).*--send\b",
     "mail command with a --send flag", False),
    (r"(?i)\bsmtp\b.*\bsend(?:mail|message)?\b",
     "SMTP send", False),
]


def load_active_approvals(root: Path) -> list[dict]:
    """Fresh (unexpired, well-formed) approval markers from jobs/*/APPROVED_FOR_SUBMIT.json.

    Freshness is read, never recomputed: a marker is active iff it has a parseable
    `expires_at` timestamp AND `now < expires_at`. Missing or unparseable `expires_at` ->
    treated as expired (fail-closed). A naive (tz-less) `expires_at` is normalized to UTC
    before comparing (legacy-writer tolerance) — it is NOT a hard fail like a missing field.
    """
    approvals = []
    jobs_dir = root / "jobs"
    if not jobs_dir.is_dir():
        return approvals
    now = datetime.now(timezone.utc)
    for marker in jobs_dir.glob(f"*/{APPROVAL_FILENAME}"):
        try:
            doc = json.loads(marker.read_text(encoding="utf-8"))
            expires_at = datetime.fromisoformat(str(doc["expires_at"]))
        except Exception:
            continue  # missing/unparseable expires_at grants nothing (fail-closed)
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if now >= expires_at:
            continue
        doc.setdefault("job_id", marker.parent.name)
        approvals.append(doc)
    return approvals


def matching_approval(cmd: str, approvals: list[dict]):
    """Approval whose job id or URL appears in the command, else None."""
    c = cmd.lower()
    for doc in approvals:
        job_id = str(doc.get("job_id", "")).lower()
        url = str(doc.get("url", "")).lower()
        bare_url = re.sub(r"^https?://", "", url)
        if job_id and job_id in c:
            return doc
        if bare_url and bare_url in c:
            return doc
    return None


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)

    cmd = str((data.get("tool_input") or {}).get("command", ""))

    hard_block = None
    submit_shaped = None
    for pattern, label, approvable in PATTERNS:
        if re.search(pattern, cmd):
            if approvable:
                submit_shaped = submit_shaped or label
            else:
                hard_block = hard_block or label

    if hard_block:
        print(f"Blocked: command looks like {hard_block}. Sending mail is human-only — "
              f"produce a draft; no approval marker unlocks send.", file=sys.stderr)
        sys.exit(2)

    if submit_shaped:
        if matching_approval(cmd, load_active_approvals(ROOT)):
            sys.exit(0)  # human-approved job, submission automation permitted
        print(f"Blocked: command looks like {submit_shaped}, and no matching human approval was "
              f"found. Automated submission needs the human to review this job's final output "
              f"(CV, cover letter, every form answer) and confirm; then record it with "
              f"`py scripts/approve_submit.py <job-id> --confirmed` and reference the job id or "
              f"URL in the command. Approvals expire after {APPROVAL_TTL_HOURS}h and never carry "
              f"to another job.", file=sys.stderr)
        sys.exit(2)

    sys.exit(0)


if __name__ == "__main__":
    main()
