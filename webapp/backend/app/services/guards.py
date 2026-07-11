"""The §2 charter invariants, re-implemented as backend code (ADR-0006).

Imported by every mutating route. The repo's Claude-Code PreToolUse hooks do NOT fire on this
out-of-band FastAPI process, so these functions ARE the guardrail here. `tests/webapp/test_charter.py`
proves the structural ones (no submit/mail route) by scanning the router source.
"""
from __future__ import annotations

from fastapi import HTTPException

from ..models import STATUSES

# Invariant 3 — loopback bind only.
LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost"}

TRUTH_AUDIT_PASS = "PASS"


def assert_loopback(host: str) -> None:
    """Raise ValueError unless host is a loopback address/hostname (carry server.py:248)."""
    if host not in LOOPBACK_HOSTS:
        raise ValueError(
            f"refusing to bind non-loopback host {host!r}; only {sorted(LOOPBACK_HOSTS)} allowed"
        )


def validate_status(new_status: str) -> str:
    """Invariant 8 helper — the target must be a known canonical status. A kanban drag maps a
    column to its canonical status before calling this; unknown values are rejected."""
    if new_status not in STATUSES:
        raise HTTPException(status_code=400, detail=f"unknown status {new_status!r}")
    return new_status


def require_truth_pass(truth_audit: str | None) -> None:
    """Invariant 5 — render/export refuses unless the truth audit is PASS (carry server.py:374)."""
    if truth_audit != TRUTH_AUDIT_PASS:
        raise HTTPException(status_code=409, detail="truth audit not PASS")


def require_confirmed(confirmed: bool) -> None:
    """Invariant 4 — committing the master CV requires an explicit {confirmed: true}."""
    if confirmed is not True:
        raise HTTPException(status_code=400, detail="confirmed must be true")
