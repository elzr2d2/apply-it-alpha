"""Revisions + structured diff (Stage 3). difflib ops shipped as JSON; apply re-audits first."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ..deps import get_conn
from ..models import DiffResult, Revision
from ..services import diffing, store, truth_audit

router = APIRouter(prefix="/api", tags=["revisions"])


@router.get("/jobs/{job_id}/revisions", response_model=list[Revision])
def list_revisions(job_id: str, kind: str = "cv", conn=Depends(get_conn)) -> list[Revision]:
    store.ensure_baseline_revision(conn, job_id, kind)
    return [Revision(**{**r, "applied": bool(r["applied"])})
            for r in store.list_revisions(conn, job_id, kind)]


@router.get("/jobs/{job_id}/diff", response_model=DiffResult)
def diff(job_id: str, kind: str = "cv", from_rev: int | None = None,
         to_rev: int | None = None, conn=Depends(get_conn)) -> DiffResult:
    store.ensure_baseline_revision(conn, job_id, kind)
    revs = store.list_revisions(conn, job_id, kind)
    if not revs:
        raise HTTPException(status_code=404, detail="no revisions to diff")
    from_no = from_rev or revs[0]["rev_no"]
    to_no = to_rev or revs[-1]["rev_no"]
    a = store.get_revision_by_no(conn, job_id, kind, from_no)
    b = store.get_revision_by_no(conn, job_id, kind, to_no)
    if not a or not b:
        raise HTTPException(status_code=404, detail="revision not found")
    return diffing.diff_text(a["content_md"], b["content_md"], job_id, kind, from_no, to_no)


@router.post("/jobs/{job_id}/revisions/{rev_id}/apply")
def apply_revision(job_id: str, rev_id: int, conn=Depends(get_conn)) -> dict:
    """Apply a proposed revision to the on-disk artifact — but ONLY after re-running the truth
    audit against the baseline (invariant 5). A FAIL refuses to write.

    A successful (PASS) apply also promotes the job-level truth_audit field to PASS
    (`store.set_truth_audit`) so the render gate (`guards.require_truth_pass`) opens for a job
    whose only PASS so far lived on the revision row, not the job -- this happens ONLY here, on a
    human-attested Apply, never from a bare pipeline-proposed revision (invariant 5).
    """
    rev = store.get_revision(conn, rev_id)
    if not rev or rev["job_id"] != job_id:
        raise HTTPException(status_code=404, detail="revision not found")
    baseline = store.get_revision_by_no(conn, job_id, rev["kind"], 1)
    ground_truth = truth_audit.gate_baseline_for_current_mode(
        baseline["content_md"] if baseline else "",
        store.read_profile("cv_master") or "",
    )
    verdict = truth_audit.verdict_for_current_mode(ground_truth, rev["content_md"], rev["kind"])
    if verdict != "PASS":
        raise HTTPException(status_code=409,
                            detail="revision failed truth audit; not applied")
    store.write_artifact(job_id, rev["kind"], rev["content_md"])
    store.mark_revision_applied(conn, rev_id)
    store.set_truth_audit(conn, job_id, verdict)
    return {"applied": True, "rev_no": rev["rev_no"], "truth_audit": verdict}
