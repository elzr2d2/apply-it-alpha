"""no_autosubmit.py — through its real public interface (stdin JSON -> exit code).
Loaded by file path since .claude/hooks/ is not an importable package.

Submission automation is approval-gated: a submit-shaped command passes only when it references a
job with a fresh jobs/<id>/APPROVED_FOR_SUBMIT.json marker. Gmail/SMTP send is hard-blocked
regardless of approvals; this hook is defense-in-depth for shell fallbacks only and does NOT see
Gmail MCP tool calls."""
import importlib.util
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "no_autosubmit", Path(__file__).resolve().parent.parent / ".claude" / "hooks" / "no_autosubmit.py")
no_autosubmit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(no_autosubmit)

JOB_ID = "2026-07-02__acme__qa-engineer"
JOB_URL = "https://boards.greenhouse.io/acme/jobs/123"


def run(monkeypatch, tmp_path, command: str) -> int:
    payload = json.dumps({"tool_input": {"command": command}})
    monkeypatch.setattr(sys, "stdin", type("S", (), {"read": lambda self=None: payload})())
    monkeypatch.setattr(json, "load", lambda f: json.loads(payload))
    monkeypatch.setattr(no_autosubmit, "ROOT", tmp_path)  # never read the real jobs/ tree
    with pytest.raises(SystemExit) as e:
        no_autosubmit.main()
    return e.value.code


def write_approval(tmp_path, job_id=JOB_ID, url=JOB_URL, age_hours=0, omit_expires_at=False,
                    naive_expires_at=False):
    """age_hours < 24 -> expires_at in the future (fresh); age_hours >= 24 -> expired."""
    job_dir = tmp_path / "jobs" / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    approved_at = datetime.now(timezone.utc) - timedelta(hours=age_hours)
    expires_at = approved_at + timedelta(hours=24)
    doc = {
        "job_id": job_id, "url": url,
        "approved_at": approved_at.isoformat(), "approved_by": "human",
    }
    if not omit_expires_at:
        doc["expires_at"] = (expires_at.replace(tzinfo=None).isoformat()
                              if naive_expires_at else expires_at.isoformat())
    (job_dir / "APPROVED_FOR_SUBMIT.json").write_text(json.dumps(doc), encoding="utf-8")


# --- Gmail send-shaped commands must block (exit 2) ---

@pytest.mark.parametrize("command", [
    "gmail_mcp_client --account me@example.com send --to hr@acme.example",
    'curl -X POST https://gmail.googleapis.com/gmail/v1/users/me/messages/send -d "{}"',
    "python -c \"service.users().messages().send(userId='me', body=msg).execute()\"",
    "mail-tool --account gmail --send --to hr@acme.example --subject hi",
    "python -m smtplib_helper smtp send --to hr@acme.example",
])
def test_send_shaped_gmail_commands_block(monkeypatch, tmp_path, command):
    assert run(monkeypatch, tmp_path, command) == 2


def test_gmail_send_blocks_even_with_a_fresh_approval(monkeypatch, tmp_path):
    write_approval(tmp_path)
    cmd = f"gmail_mcp_client send --to hr@acme.example  # {JOB_ID}"
    assert run(monkeypatch, tmp_path, cmd) == 2


# --- Draft/search/list-shaped commands must NOT block (exit 0) ---

@pytest.mark.parametrize("command", [
    "gmail_mcp_client --account me@example.com draft --to hr@acme.example --body 'thanks'",
    "gmail_mcp_client create-draft --thread abc123",
    "gmail_mcp_client search --query 'from:recruiter'",
    "gmail_mcp_client list --label INBOX",
    "python scripts/match_job.py --from hr@acme.example --subject 'update'",
])
def test_draft_and_search_shaped_commands_do_not_block(monkeypatch, tmp_path, command):
    assert run(monkeypatch, tmp_path, command) == 0


# --- Submit patterns block without approval (no regression) ---

@pytest.mark.parametrize("command", [
    "playwright test apply_to_job.spec.ts  # submit application on greenhouse",
    'curl -X POST https://boards.greenhouse.io/acme/jobs/123/apply -d "resume=..."',
    "python -c \"requests.post('https://api.lever.co/v1/apply', data=payload)\"",
    "curl https://drushim.co.il/apply/12345 -X POST",
])
def test_board_submit_patterns_block_without_approval(monkeypatch, tmp_path, command):
    assert run(monkeypatch, tmp_path, command) == 2


# --- Approval gate: fresh marker + job reference unlocks submit automation ---

def test_fresh_approval_with_url_reference_allows_submit(monkeypatch, tmp_path):
    write_approval(tmp_path)
    cmd = f'curl -X POST {JOB_URL}/apply -d "resume=..."'
    assert run(monkeypatch, tmp_path, cmd) == 0


def test_fresh_approval_with_job_id_reference_allows_submit(monkeypatch, tmp_path):
    write_approval(tmp_path)
    cmd = f"playwright run apply.spec.ts --job {JOB_ID}  # submit application"
    assert run(monkeypatch, tmp_path, cmd) == 0


def test_expired_approval_blocks(monkeypatch, tmp_path):
    write_approval(tmp_path, age_hours=25)
    cmd = f'curl -X POST {JOB_URL}/apply -d "resume=..."'
    assert run(monkeypatch, tmp_path, cmd) == 2


def test_approval_for_other_job_does_not_unlock(monkeypatch, tmp_path):
    write_approval(tmp_path, job_id="2026-07-02__other__role",
                   url="https://boards.greenhouse.io/other/jobs/999")
    cmd = f'curl -X POST {JOB_URL}/apply -d "resume=..."'
    assert run(monkeypatch, tmp_path, cmd) == 2


def test_submit_command_without_job_reference_blocks_despite_approval(monkeypatch, tmp_path):
    write_approval(tmp_path)
    cmd = "playwright test apply_to_job.spec.ts  # submit application on some board"
    assert run(monkeypatch, tmp_path, cmd) == 2


def test_malformed_approval_marker_grants_nothing(monkeypatch, tmp_path):
    job_dir = tmp_path / "jobs" / JOB_ID
    job_dir.mkdir(parents=True)
    (job_dir / "APPROVED_FOR_SUBMIT.json").write_text("not json", encoding="utf-8")
    cmd = f'curl -X POST {JOB_URL}/apply -d "resume=..."'
    assert run(monkeypatch, tmp_path, cmd) == 2


def test_missing_expires_at_reads_as_expired(monkeypatch, tmp_path):
    write_approval(tmp_path, omit_expires_at=True)
    cmd = f'curl -X POST {JOB_URL}/apply -d "resume=..."'
    assert run(monkeypatch, tmp_path, cmd) == 2


def test_expired_expires_at_blocks(monkeypatch, tmp_path):
    write_approval(tmp_path, age_hours=25)  # approved_at 25h ago -> expires_at 1h in the past
    cmd = f'curl -X POST {JOB_URL}/apply -d "resume=..."'
    assert run(monkeypatch, tmp_path, cmd) == 2


def test_fresh_expires_at_allows(monkeypatch, tmp_path):
    write_approval(tmp_path)  # age_hours=0 -> expires_at ~24h in the future
    cmd = f'curl -X POST {JOB_URL}/apply -d "resume=..."'
    assert run(monkeypatch, tmp_path, cmd) == 0


def test_naive_tz_future_expires_at_normalizes_and_allows(monkeypatch, tmp_path):
    write_approval(tmp_path, naive_expires_at=True)
    cmd = f'curl -X POST {JOB_URL}/apply -d "resume=..."'
    assert run(monkeypatch, tmp_path, cmd) == 0


def test_ordinary_curl_without_intent_does_not_block(monkeypatch, tmp_path):
    assert run(monkeypatch, tmp_path, "curl -X POST https://example.com/health") == 0


# --- ADR-0007 S7: the Greenhouse apply-driver CLI invocation is governed by this hook (§8) ---
# The driver's real invocation shape is `py scripts/apply_greenhouse.py <job-id> --submit`. ADR-0007
# §8 claims this is already matched submit-shaped/approvable by no_autosubmit.py, independent of the
# driver's own in-code approval re-check (defense #2). These tests pin that claim against the hook's
# real matcher and decision path -- not a re-implementation of the regexes.

DRIVER_JOB_ID = "2026-07-11__acme__ai-engineer"
DRIVER_JOB_URL = "https://boards.greenhouse.io/acme/jobs/456"


def test_driver_submit_invocation_is_matched_submit_shaped_and_approvable():
    """The literal `--submit` CLI string must hit the hook's real PATTERNS table as submit-shaped
    (approvable=True), via the actual matcher -- not a hand-rolled regex check."""
    cmd = f"py scripts/apply_greenhouse.py {DRIVER_JOB_ID} --submit"
    matched = [(label, approvable) for pattern, label, approvable in no_autosubmit.PATTERNS
               if re.search(pattern, cmd)]
    assert matched, "expected the driver's --submit invocation to match a PATTERNS entry"
    assert all(approvable for _, approvable in matched), (
        "driver --submit invocation must only match approvable=True patterns (unlockable by a "
        "fresh marker), never a hard_block (approvable=False, e.g. Gmail-send) pattern")


def test_driver_submit_invocation_blocks_without_approval(monkeypatch, tmp_path):
    cmd = f"py scripts/apply_greenhouse.py {DRIVER_JOB_ID} --submit"
    assert run(monkeypatch, tmp_path, cmd) == 2


def test_driver_submit_invocation_with_fresh_approval_allows(monkeypatch, tmp_path):
    write_approval(tmp_path, job_id=DRIVER_JOB_ID, url=DRIVER_JOB_URL)
    cmd = f"py scripts/apply_greenhouse.py {DRIVER_JOB_ID} --submit"
    assert run(monkeypatch, tmp_path, cmd) == 0


def test_driver_submit_invocation_with_expired_approval_blocks(monkeypatch, tmp_path):
    write_approval(tmp_path, job_id=DRIVER_JOB_ID, url=DRIVER_JOB_URL, age_hours=25)
    cmd = f"py scripts/apply_greenhouse.py {DRIVER_JOB_ID} --submit"
    assert run(monkeypatch, tmp_path, cmd) == 2


def test_driver_review_mode_invocation_is_not_matched_by_this_hook(monkeypatch, tmp_path):
    """Pins the hook's ACTUAL current behavior for the no-`--submit` (review/fill-only) driver
    invocation, rather than assuming it. The only board-submit pattern requires an apply/submit
    intent word to appear AFTER "greenhouse" in the command text (BOARDS.*INTENT); in
    "apply_greenhouse.py" the word "apply" sits *before* "greenhouse" (it's the script's module
    name), and a bare job id carries no trailing intent word. So this exact invocation shape is
    NOT matched as submit-shaped here and passes this hook (exit 0) with no approval marker at all.
    """
    cmd = f"py scripts/apply_greenhouse.py {DRIVER_JOB_ID}"
    # Review-mode runs also require the marker at the shell layer (defense #1 is intent-based, not
    # flag-aware) -- this hook alone does not gate this no-flag shape; the driver's own in-code
    # re-check (ADR-0007 §4/§5, defense #2) is what closes this gap.
    assert run(monkeypatch, tmp_path, cmd) == 0
