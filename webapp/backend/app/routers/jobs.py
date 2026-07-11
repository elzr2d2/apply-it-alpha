"""Board + jobs routes (Stage 2). Derived kanban column + doc-readiness; human status bumps."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ..deps import get_conn
from ..models import BoardJob, CreateJobRequest, DocReadiness, StatusUpdate
from ..services import guards, store

router = APIRouter(prefix="/api", tags=["jobs"])

_FOLLOW_UP = {"waiting", "hr_contacted", "follow_up_needed"}


def doc_readiness(job: dict) -> DocReadiness:
    jid = job["id"]
    return DocReadiness(
        analysis=store.artifact_exists(jid, "analysis"),
        cv=store.artifact_exists(jid, "cv"),
        audit=job.get("truth_audit") == guards.TRUTH_AUDIT_PASS,
        letter=store.artifact_exists(jid, "cover_letter"),
        approved=(store.config.jobs_dir() / jid / "APPROVED_FOR_SUBMIT.json").exists(),
    )


def derive_column(job: dict, r: DocReadiness) -> str:
    status = job.get("status", "found")
    if status == "found":
        return "To Review" if r.analysis else "Found"
    if status == "to_apply":
        if r.audit and r.cv and r.letter:
            return "Ready to Submit"
        return "Tailoring"
    return {
        "applied": "Applied", "interview": "Interview", "offer": "Offer",
        "rejected": "Rejected", "skipped": "Skipped",
    }.get(status, "Follow-up" if status in _FOLLOW_UP else "Found")


@router.get("/jobs", response_model=list[BoardJob])
def list_jobs(conn=Depends(get_conn)) -> list[BoardJob]:
    out: list[BoardJob] = []
    for job in store.list_jobs(conn):
        r = doc_readiness(job)
        out.append(BoardJob(
            id=job["id"], company=job["company"], role=job["role"],
            location=job.get("location"), match_score=job.get("match_score"),
            decision=job.get("decision"), status=job["status"],
            column=derive_column(job, r), next_action=job.get("next_action") or "",
            next_action_date=job.get("next_action_date"), readiness=r,
            truth_audit=job.get("truth_audit"),
        ))
    return out


@router.post("/jobs/{job_id}/status", response_model=BoardJob)
def set_status(job_id: str, body: StatusUpdate, conn=Depends(get_conn)) -> BoardJob:
    guards.validate_status(body.status)
    try:
        store.update_status(conn, job_id, body.status, body.next, body.date)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    job = store.get_job(conn, job_id)
    r = doc_readiness(job)
    return BoardJob(
        id=job["id"], company=job["company"], role=job["role"], location=job.get("location"),
        match_score=job.get("match_score"), decision=job.get("decision"), status=job["status"],
        column=derive_column(job, r), next_action=job.get("next_action") or "",
        next_action_date=job.get("next_action_date"), readiness=r, truth_audit=job.get("truth_audit"),
    )


@router.post("/jobs")
def create_job(body: CreateJobRequest, conn=Depends(get_conn)) -> dict:
    if not body.company.strip() or not body.role.strip():
        raise HTTPException(status_code=400, detail="company and role are required")
    meta = store.create_job(conn, company=body.company.strip(), role=body.role.strip(),
                            url=body.url, source=body.source, jd_text=body.jd_text,
                            location=body.location)
    return {"job_id": meta["id"], "status": meta["status"]}
