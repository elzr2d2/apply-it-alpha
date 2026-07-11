"""Final actions (Stage 7). Open official URL (client-side window.open), human-attested status
changes, and render. NO auto-submit and NO mail path exist here — invariants 1, 2, 8."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from .. import config
from ..deps import get_conn
from ..services import guards, store
from ..vendor import render

router = APIRouter(prefix="/api", tags=["actions"])


@router.get("/jobs/{job_id}/open-url")
def open_url(job_id: str, conn=Depends(get_conn)) -> dict:
    """Return the official posting URL for the CLIENT to window.open. The backend never fetches
    or drives the page (invariant 7)."""
    job = store.get_job(conn, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job not found")
    return {"job_id": job_id, "url": job.get("url") or ""}


@router.post("/jobs/{job_id}/mark-submitted")
def mark_submitted(job_id: str, conn=Depends(get_conn)) -> dict:
    """Human-attested record only: status → applied. This is a status change, NOT an action on
    any external site — nothing is submitted anywhere (invariant 1)."""
    try:
        job = store.update_status(conn, job_id, "applied",
                                  next_action="Human attested submission")
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"job_id": job_id, "status": job["status"]}


@router.post("/jobs/{job_id}/save-later")
def save_later(job_id: str, conn=Depends(get_conn)) -> dict:
    try:
        job = store.update_status(conn, job_id, "to_apply")
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"job_id": job_id, "status": job["status"]}


@router.post("/jobs/{job_id}/cancel")
def cancel(job_id: str, conn=Depends(get_conn)) -> dict:
    try:
        job = store.update_status(conn, job_id, "skipped")
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"job_id": job_id, "status": job["status"]}


@router.post("/jobs/{job_id}/render")
def render_cv(job_id: str, conn=Depends(get_conn)) -> dict:
    """Export cv_tailored.md to docx/pdf — refuses with 409 unless truth_audit == PASS
    (invariant 5, carries server.py:374)."""
    job = store.get_job(conn, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job not found")
    guards.require_truth_pass(job.get("truth_audit"))
    cv_path = store.artifact_path(job_id, "cv")
    if not cv_path or not cv_path.exists():
        raise HTTPException(status_code=404, detail="cv_tailored.md not found")
    try:
        docx_path, pdf_path = render.render(cv_path)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"docx": _display_path(docx_path), "pdf": _display_path(pdf_path)}


def _display_path(path) -> str:
    """Repo-relative path when inside REPO_ROOT (the common case); otherwise the absolute
    path as-is, e.g. when APPLYIT_DATA_ROOT points outside the repo."""
    try:
        return str(path.relative_to(config.REPO_ROOT))
    except ValueError:
        return str(path)
