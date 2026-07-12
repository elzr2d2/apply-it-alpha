"""Revision allocation is collision-free (ADR-0008 §6): rev_no is allocated inside a
serialized write (per-job lock + immediate transaction), enforced by
UNIQUE(job_id, kind, rev_no), and retried once on a constraint collision — never
overwritten, never crashing a simultaneous proposal."""
import sqlite3
import threading

import pytest

from app import db
from app.services import store

JOB = "2026-07-12__acme__qa-engineer"


@pytest.fixture()
def conn(tmp_data_root):
    c = db.connect()
    db.migrate(c)
    yield c
    c.close()


def test_simultaneous_proposals_get_distinct_rev_nos(conn, tmp_data_root):
    """Concurrent writers (own connection each) must all land with unique, gapless rev_nos."""
    per_thread, n_threads = 5, 4
    errors: list[Exception] = []
    start = threading.Barrier(n_threads)

    def propose(i: int):
        c = db.connect()
        try:
            start.wait()
            for k in range(per_thread):
                store.add_revision(c, JOB, "cv", f"draft t{i} n{k}", origin="manual")
        except Exception as exc:
            errors.append(exc)
        finally:
            c.close()

    threads = [threading.Thread(target=propose, args=(i,)) for i in range(n_threads)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    revs = store.list_revisions(conn, JOB, "cv")
    nos = [r["rev_no"] for r in revs]
    assert sorted(nos) == list(range(1, n_threads * per_thread + 1))


def test_collision_retries_once_instead_of_crashing(conn, monkeypatch):
    """Deterministic stale-allocation interleaving: first attempt reads a rev_no that another
    writer already took; the UNIQUE constraint fires and the write retries with a fresh number."""
    store.add_revision(conn, JOB, "cv", "first draft")  # occupies rev_no 1

    real = store.next_rev_no
    calls = {"n": 0}

    def stale_once(c, job_id, kind):
        calls["n"] += 1
        if calls["n"] == 1:
            return 1  # stale: already taken
        return real(c, job_id, kind)

    monkeypatch.setattr(store, "next_rev_no", stale_once)
    rev = store.add_revision(conn, JOB, "cv", "second draft")
    assert rev["rev_no"] == 2
    assert rev["content_md"] == "second draft"
    contents = {r["rev_no"]: r["content_md"] for r in store.list_revisions(conn, JOB, "cv")}
    assert contents == {1: "first draft", 2: "second draft"}


def test_exhausted_retry_raises_not_overwrites(conn, monkeypatch):
    store.add_revision(conn, JOB, "cv", "first draft")
    monkeypatch.setattr(store, "next_rev_no", lambda c, j, k: 1)  # forever stale
    with pytest.raises(sqlite3.IntegrityError):
        store.add_revision(conn, JOB, "cv", "colliding draft")
    contents = {r["rev_no"]: r["content_md"] for r in store.list_revisions(conn, JOB, "cv")}
    assert contents == {1: "first draft"}


def test_allocation_continues_after_restart(conn, tmp_data_root):
    store.add_revision(conn, JOB, "cv", "v1")
    store.add_revision(conn, JOB, "cv", "v2")
    conn.close()

    fresh = db.connect()
    try:
        rev = store.add_revision(fresh, JOB, "cv", "after restart")
        assert rev["rev_no"] == 3
    finally:
        fresh.close()
