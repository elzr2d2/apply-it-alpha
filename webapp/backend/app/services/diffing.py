"""Structured line-level diff computed server-side with `difflib` (ADR-0006 §3).

Ships a list of ops (equal | add | del | rewrite) as JSON to a dumb React <DiffView>. Word-level
highlighting inside a rewrite is left to the client; the backend guarantees a stable, structured
op stream. Pure functions, no I/O — trivially unit-testable over before/after fixtures.
"""
from __future__ import annotations

import difflib

from ..models import DiffOp, DiffResult


def diff_text(before: str, after: str, job_id: str = "", kind: str = "",
              from_rev: int | None = None, to_rev: int | None = None) -> DiffResult:
    a = (before or "").splitlines()
    b = (after or "").splitlines()
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    ops: list[DiffOp] = []
    added = removed = rewritten = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            ops.append(DiffOp(op="equal", before="\n".join(a[i1:i2]), after="\n".join(b[j1:j2])))
        elif tag == "insert":
            ops.append(DiffOp(op="add", after="\n".join(b[j1:j2])))
            added += j2 - j1
        elif tag == "delete":
            ops.append(DiffOp(op="del", before="\n".join(a[i1:i2])))
            removed += i2 - i1
        elif tag == "replace":
            ops.append(DiffOp(op="rewrite", before="\n".join(a[i1:i2]), after="\n".join(b[j1:j2])))
            rewritten += max(i2 - i1, j2 - j1)
    return DiffResult(job_id=job_id, kind=kind, from_rev=from_rev, to_rev=to_rev,
                      ops=ops, added=added, removed=removed, rewritten=rewritten)
