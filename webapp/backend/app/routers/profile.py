"""Profile Center (Stage 7). Read preferences/voice/master; two-step GATED master CV replace
(invariant 4): stage validates + writes a pending file only; commit requires {confirmed: true}."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..models import CvCommitRequest, CvStageRequest
from ..services import diffing, guards, store
from ..vendor import render

router = APIRouter(prefix="/api/profile", tags=["profile"])


@router.get("/preferences")
def preferences() -> dict:
    return {"content": store.read_profile("preferences") or ""}


@router.get("/voice")
def voice() -> dict:
    return {"content": store.read_profile("voice") or ""}


@router.get("/cv-master")
def cv_master() -> dict:
    return {"content": store.read_profile("cv_master") or ""}


@router.post("/cv-master/stage")
def stage(body: CvStageRequest) -> dict:
    """Validate the uploaded CV (render.parse_markdown) and write it ONLY to the pending file.
    Also returns a diff vs the current master so the human can review before committing."""
    if not body.content or not body.content.strip():
        raise HTTPException(status_code=400, detail="content is required")
    try:
        parsed = render.parse_markdown(body.content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    store.stage_master(body.content)
    headings = [b.text for b in parsed.blocks if getattr(b, "kind", "") in ("h1", "h2")]
    current = store.read_profile("cv_master") or ""
    diff = diffing.diff_text(current, body.content, kind="cv_master")
    return {"ok": True, "headings": headings, "diff": diff.model_dump()}


@router.post("/cv-master/commit")
def commit(body: CvCommitRequest) -> dict:
    """Commit the staged pending CV to the master file. Requires {confirmed: true} (invariant 4)."""
    guards.require_confirmed(body.confirmed)
    try:
        return store.commit_master()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
