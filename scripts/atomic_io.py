#!/usr/bin/env python3
"""Atomic writes + per-job serialization for durable state files (ADR-0008 §3).

Durable files (`data/jobs.json`, `jobs/<id>/meta.json`, artifacts) must never be observable
half-written: write to a temp file in the destination directory, flush + fsync, close, then
`os.replace` — a reader sees the previous complete file or the new complete file, nothing else.

Stdlib-only with no repo imports so the webapp backend can vendor it byte-identically at
`webapp/backend/app/vendor/atomic_io.py` (enforced by test_vendor_sync.py).
"""
from __future__ import annotations

import os
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

# On Windows os.replace fails with PermissionError while another handle has the target open
# (readers don't share delete access); the window is microseconds, so a short bounded retry
# rides it out instead of surfacing a spurious crash to the caller.
_REPLACE_ATTEMPTS = 10
_REPLACE_BACKOFF_S = 0.01

_LOCKS: dict[str, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()


def atomic_write_text(path: Path | str, content: str, encoding: str = "utf-8") -> None:
    """Atomically replace `path` with `content`, creating parent directories as needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding=encoding) as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        for attempt in range(_REPLACE_ATTEMPTS):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:
                if attempt == _REPLACE_ATTEMPTS - 1:
                    raise
                time.sleep(_REPLACE_BACKOFF_S)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


@contextmanager
def job_lock(job_id: str) -> Iterator[None]:
    """Serialize mutations for one job within this process (ADR-0008 §3).

    Locks are keyed by opaque id and live for the process lifetime. Cross-process writers are
    out of scope for alpha.1: the backend is single-process, and CLI scripts are run one at a
    time by a human; atomic replace alone already prevents cross-process corruption.
    """
    with _LOCKS_GUARD:
        lock = _LOCKS.setdefault(job_id, threading.Lock())
    with lock:
        yield
