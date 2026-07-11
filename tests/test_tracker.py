"""upsert_tracker() — through the public function, ROOT sandboxed to tmp.
Observable behavior: the JSON file on disk. Oracles are the dicts the test itself passed."""
from add_job import upsert_tracker
from helpers import write_tracker, read_json


def tracker(root):
    return read_json(root / "data" / "jobs.json")


def test_creates_file_and_parent_dir_when_absent(sandbox):
    meta = {"id": "a", "company": "C", "role": "R", "status": "found"}
    upsert_tracker(meta)
    assert tracker(sandbox) == [meta]


def test_appends_distinct_ids_in_order(sandbox):
    upsert_tracker({"id": "a"})
    upsert_tracker({"id": "b"})
    assert [j["id"] for j in tracker(sandbox)] == ["a", "b"]


def test_same_id_replaces_not_duplicates(sandbox):
    write_tracker(sandbox, [{"id": "a", "status": "found"}])
    upsert_tracker({"id": "a", "status": "applied"})
    jobs = tracker(sandbox)
    assert len(jobs) == 1
    assert jobs[0]["status"] == "applied"


def test_whitespace_only_file_is_tolerated(sandbox):
    p = sandbox / "data" / "jobs.json"
    p.parent.mkdir(parents=True)
    p.write_text("   ")
    upsert_tracker({"id": "a"})
    assert len(tracker(sandbox)) == 1
