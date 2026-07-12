"""Behavior tests for scripts/atomic_io.py — atomic durable-file writes (ADR-0008 §3).

A reader must only ever see the previous complete file or the new complete file, never a
truncated intermediate; same-job mutations serialize through job_lock.
"""
import json
import threading
import time

import pytest

import atomic_io


def test_write_creates_parents_and_content(tmp_path):
    p = tmp_path / "jobs" / "some-id" / "meta.json"
    atomic_io.atomic_write_text(p, '{"x": 1}\n')
    assert json.loads(p.read_text(encoding="utf-8")) == {"x": 1}


def test_overwrite_replaces_content(tmp_path):
    p = tmp_path / "jobs.json"
    atomic_io.atomic_write_text(p, "old")
    atomic_io.atomic_write_text(p, "new")
    assert p.read_text(encoding="utf-8") == "new"


def test_failed_replace_leaves_original_intact_and_no_temp(tmp_path, monkeypatch):
    p = tmp_path / "jobs.json"
    atomic_io.atomic_write_text(p, '{"jobs": []}')

    def boom(src, dst):
        raise OSError("simulated crash between write and replace")

    monkeypatch.setattr(atomic_io.os, "replace", boom)
    with pytest.raises(OSError):
        atomic_io.atomic_write_text(p, "{trunc")
    assert json.loads(p.read_text(encoding="utf-8")) == {"jobs": []}
    assert [f for f in p.parent.iterdir()] == [p], "temp file must be cleaned up on failure"


def test_reader_never_observes_partial_payload(tmp_path):
    """Continuous reader against repeated large rewrites: every read parses as one of the
    complete payloads. This is the truncated-JSON crash scenario from ADR-0008 context."""
    p = tmp_path / "meta.json"
    pad = "x" * 20000
    payloads = [json.dumps({"n": i, "pad": pad}) for i in range(2)]
    atomic_io.atomic_write_text(p, payloads[0])

    stop = threading.Event()
    errors: list[Exception] = []

    def reader():
        while not stop.is_set():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                assert data["pad"] == pad
            except PermissionError:
                # Windows: transient sharing violation while os.replace swaps the file.
                # Not a corruption — the open fails whole; no partial bytes are readable.
                continue
            except Exception as exc:  # partial/truncated content
                errors.append(exc)

    t = threading.Thread(target=reader)
    t.start()
    try:
        for i in range(50):
            atomic_io.atomic_write_text(p, payloads[i % 2])
    finally:
        stop.set()
        t.join()
    assert errors == []


def test_job_lock_serializes_same_job():
    active = 0
    max_active = 0
    guard = threading.Lock()

    def work():
        nonlocal active, max_active
        with atomic_io.job_lock("2026-07-12__acme__qa"):
            with guard:
                active += 1
                max_active = max(max_active, active)
            time.sleep(0.002)
            with guard:
                active -= 1

    threads = [threading.Thread(target=work) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert max_active == 1


def test_job_lock_different_jobs_are_independent():
    # nested acquisition across distinct jobs must not deadlock
    with atomic_io.job_lock("job-a"):
        with atomic_io.job_lock("job-b"):
            pass
