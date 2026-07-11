"""status.py — through its real public interface (the CLI / argv), ROOT sandboxed.
main() sys.exit(str) on error, which yields a truthy (non-zero) SystemExit code."""
import sys
from datetime import date
import pytest

import status
from helpers import write_tracker, write_meta, read_json

JID = "2026-01-01__c__r"

# The status vocabulary, typed from the spec (CLAUDE.md) — an independent oracle,
# deliberately NOT `status.VALID` so this pins the code against the spec.
SPEC_STATUSES = {
    "found", "to_apply", "applied", "waiting", "hr_contacted",
    "interview", "offer", "rejected", "follow_up_needed", "skipped",
}


def base_meta():
    return {"id": JID, "company": "C", "role": "R", "status": "found",
            "status_history": [{"status": "found", "date": "2026-01-01"}]}


def seed(root):
    write_meta(root, JID, base_meta())
    write_tracker(root, [base_meta()])


def run(monkeypatch, argv):
    monkeypatch.setattr(sys, "argv", ["status.py"] + argv)
    status.main()


def test_valid_transition_updates_meta_and_tracker_and_logs_history(sandbox, monkeypatch):
    seed(sandbox)
    run(monkeypatch, [JID, "applied"])
    meta = read_json(sandbox / "jobs" / JID / "meta.json")
    assert meta["status"] == "applied"
    assert len(meta["status_history"]) == 2                       # was 1, now 2
    assert meta["status_history"][-1]["status"] == "applied"
    assert meta["status_history"][-1]["date"] == date.today().isoformat()
    assert read_json(sandbox / "data" / "jobs.json")[0]["status"] == "applied"


def test_invalid_status_exits_nonzero_and_does_not_write(sandbox, monkeypatch):
    seed(sandbox)
    with pytest.raises(SystemExit) as e:
        run(monkeypatch, [JID, "banana"])
    assert e.value.code                                           # truthy => nonzero
    assert read_json(sandbox / "jobs" / JID / "meta.json")["status"] == "found"


def test_missing_job_folder_exits_nonzero(sandbox, monkeypatch):
    write_tracker(sandbox, [])
    with pytest.raises(SystemExit) as e:
        run(monkeypatch, ["no-such-id", "applied"])
    assert e.value.code


def test_too_few_args_exits_with_usage(sandbox, monkeypatch):
    with pytest.raises(SystemExit) as e:
        run(monkeypatch, ["only-one-arg"])
    assert e.value.code


def test_next_and_date_flags_are_recorded(sandbox, monkeypatch):
    seed(sandbox)
    run(monkeypatch, [JID, "waiting", "--next", "ping recruiter", "--date", "2026-07-15"])
    meta = read_json(sandbox / "jobs" / JID / "meta.json")
    assert meta["next_action"] == "ping recruiter"
    assert meta["next_action_date"] == "2026-07-15"


@pytest.mark.parametrize("new_status", sorted(SPEC_STATUSES))
def test_every_spec_status_is_accepted(sandbox, monkeypatch, new_status):
    seed(sandbox)
    run(monkeypatch, [JID, new_status])
    assert read_json(sandbox / "jobs" / JID / "meta.json")["status"] == new_status


def test_code_vocabulary_matches_spec():
    # cross-check the code's VALID set against the independently-typed spec set
    assert status.VALID == SPEC_STATUSES
