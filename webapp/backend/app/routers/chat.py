"""Pipeline + adjustment chat (Stage 4/7), streamed over SSE.

Adjust produces a *proposed* revision (never auto-applied) plus its diff; the human clicks Apply
(revisions router) which re-audits before writing. Every request creates a revision row.
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from ..deps import get_conn
from ..models import AdjustRequest
from ..services import diffing, pipeline, store, truth_audit

router = APIRouter(prefix="/api", tags=["chat"])


def _sse(events) -> StreamingResponse:
    def gen():
        for ev in events:
            yield f"event: agent-step\ndata: {json.dumps(ev)}\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream")


@router.post("/jobs/{job_id}/run/{stage}")
def run_stage(job_id: str, stage: str, conn=Depends(get_conn)) -> StreamingResponse:
    return _sse(pipeline.run_stage_events(conn, job_id, stage))


@router.post("/jobs/{job_id}/adjust")
def adjust(job_id: str, body: AdjustRequest, kind: str = "cv", conn=Depends(get_conn)) -> dict:
    """NL change request → new PROPOSED revision + diff. Reorder-only transform keeps it truthful;
    nothing is written to disk here."""
    store.ensure_baseline_revision(conn, job_id, kind)
    revs = store.list_revisions(conn, job_id, kind)
    current = revs[-1]["content_md"] if revs else (store.read_artifact(job_id, kind) or "")
    new_md, note = pipeline.propose_adjustment(current, body.message)
    # Truth-audit ground truth is strategy-dependent (see gate_baseline_for_current_mode): mock's
    # reorder audit uses the rev_no 1 draft it derived from (never rev_no 0, which — for cv — may
    # hold the master CV seeded only so the review panel's default diff is real); the claim-based
    # strategies (cli/api) always audit against the master CV itself.
    baseline_rev = store.get_revision_by_no(conn, job_id, kind, 1)
    baseline = truth_audit.gate_baseline_for_current_mode(
        baseline_rev["content_md"] if baseline_rev else current,
        store.read_profile("cv_master") or "",
    )
    verdict = truth_audit.verdict_for_current_mode(baseline, new_md, kind)

    store.add_chat(conn, "job", job_id, "user", body.message)
    rev = store.add_revision(conn, job_id, kind, new_md, origin="adjustment_chat", truth_audit=verdict)
    store.add_chat(conn, "job", job_id, "assistant", note, produced_rev=rev["id"])

    prev_no = revs[-1]["rev_no"] if revs else rev["rev_no"]
    diff = diffing.diff_text(current, new_md, job_id, kind, prev_no, rev["rev_no"])
    return {"note": note, "revision": {**rev, "applied": bool(rev["applied"])},
            "diff": diff.model_dump(), "truth_audit": verdict}


@router.get("/jobs/{job_id}/chat")
def chat_log(job_id: str, conn=Depends(get_conn)) -> list[dict]:
    return store.list_chat(conn, "job", job_id)
