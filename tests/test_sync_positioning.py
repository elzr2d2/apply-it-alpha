"""sync_positioning.py — through its real public interface (the CLI / argv), ROOT sandboxed.
main() sys.exit(str) on error, which yields a truthy (non-zero) SystemExit code."""
import sys
import pytest

import sync_positioning
from helpers import write_tracker, write_meta, read_json

JID = "2026-01-01__c__r"

POSITIONING = {
    "positioning_mode": "AI Platform / Internal Tools",
    "positioning_confidence": 0.51,
    "positioning_runner_up": "AI SDLC / DevTools",
    "positioning_why": "keyword tally only (no Tier-1 hit): platform, frameworks",
}


def base_meta(**extra):
    meta = {"id": JID, "company": "C", "role": "R", "status": "found",
             "status_history": [{"status": "found", "date": "2026-01-01"}]}
    meta.update(extra)
    return meta


def run(monkeypatch, argv):
    monkeypatch.setattr(sys, "argv", ["sync_positioning.py"] + argv)
    sync_positioning.main()


def test_full_copy_from_meta_leaves_status_and_history_untouched(sandbox, monkeypatch):
    meta = base_meta(**POSITIONING)
    write_meta(sandbox, JID, meta)
    write_tracker(sandbox, [base_meta()])                         # tracker lacks all 4 fields
    run(monkeypatch, ["--id", JID])
    record = read_json(sandbox / "data" / "jobs.json")[0]
    for field, value in POSITIONING.items():
        assert record[field] == value
    assert record["status"] == "found"
    assert record["status_history"] == [{"status": "found", "date": "2026-01-01"}]


def test_stale_record_is_corrected_to_match_meta(sandbox, monkeypatch):
    meta = base_meta(**POSITIONING)
    write_meta(sandbox, JID, meta)
    stale = base_meta(
        positioning_mode="AI Platform / Internal Tools",
        positioning_confidence=0.51,
        positioning_runner_up="AI SDLC / DevTools",
    )                                                              # missing positioning_why, like the live sample record
    write_tracker(sandbox, [stale])
    run(monkeypatch, ["--id", JID])
    record = read_json(sandbox / "data" / "jobs.json")[0]
    for field, value in POSITIONING.items():
        assert record[field] == value


def test_missing_meta_exits_nonzero_and_does_not_write(sandbox, monkeypatch):
    write_tracker(sandbox, [base_meta()])
    with pytest.raises(SystemExit) as e:
        run(monkeypatch, ["--id", JID])
    assert e.value.code
    record = read_json(sandbox / "data" / "jobs.json")[0]
    assert "positioning_mode" not in record


def test_unmatched_id_exits_nonzero_and_does_not_write(sandbox, monkeypatch):
    write_meta(sandbox, JID, base_meta(**POSITIONING))
    write_tracker(sandbox, [])                                    # tracker has no record for JID
    with pytest.raises(SystemExit) as e:
        run(monkeypatch, ["--id", JID])
    assert e.value.code
    assert read_json(sandbox / "data" / "jobs.json") == []


def test_other_records_are_left_untouched(sandbox, monkeypatch):
    other_id = "2026-02-02__d__s"
    other = {"id": other_id, "company": "D", "role": "S", "status": "applied"}
    write_meta(sandbox, JID, base_meta(**POSITIONING))
    write_tracker(sandbox, [other, base_meta()])
    run(monkeypatch, ["--id", JID])
    jobs = read_json(sandbox / "data" / "jobs.json")
    untouched = next(j for j in jobs if j["id"] == other_id)
    assert untouched == other
