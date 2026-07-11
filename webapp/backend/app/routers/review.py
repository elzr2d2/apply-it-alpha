"""Review page payload (Stage 5/7). One GET assembles scores, summaries, claims, artifacts."""
from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException

from ..deps import get_conn
from ..models import Claim, ReviewPayload
from ..services import scoring, store, truth_audit

router = APIRouter(prefix="/api", tags=["review"])


def _sections(md: str) -> dict[str, str]:
    """Split markdown into {heading_lower: body} on '## ' headings."""
    out: dict[str, str] = {}
    cur = None
    buf: list[str] = []
    for line in (md or "").splitlines():
        m = re.match(r"^#{2,3}\s+(.*)", line)
        if m:
            if cur is not None:
                out[cur] = "\n".join(buf).strip()
            cur = m.group(1).strip().lower()
            buf = []
        elif cur is not None:
            buf.append(line)
    if cur is not None:
        out[cur] = "\n".join(buf).strip()
    return out


def _list_items(body: str) -> list[str]:
    items = []
    for line in body.splitlines():
        s = line.strip()
        m = re.match(r"^(?:[-*]|\d+\.)\s+(.*)", s)
        if m:
            items.append(re.sub(r"\*\*", "", m.group(1)).strip())
    return items


def _pick(sections: dict[str, str], *keywords: str) -> str:
    for head, body in sections.items():
        if any(k in head for k in keywords):
            return body
    return ""


def _matches(sections: dict[str, str]) -> list[str]:
    """Explicit matches/strengths section if present, else the rationale as sentences."""
    items = _list_items(_pick(sections, "match", "strength", "fit"))
    if items:
        return items
    rationale = _pick(sections, "rationale", "why", "summary")
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", rationale.replace("\n", " ")) if len(s.strip()) > 25]
    return sentences[:4]


def _claims(cv_md: str, master_md: str, cap: int = 12) -> list[Claim]:
    """Honest evidence check: for each CV bullet, is its wording backed by the master CV?

    Delegates to `truth_audit.evaluate_claims`, the ONE shared implementation also used by the
    `cli` truth-audit strategy — no duplicate/drifting heuristic here.
    """
    return [Claim(**c) for c in truth_audit.evaluate_claims(cv_md, master_md, cap)]


@router.get("/jobs/{job_id}/review", response_model=ReviewPayload)
def review(job_id: str, conn=Depends(get_conn)) -> ReviewPayload:
    job = store.get_job(conn, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job not found")

    analysis = store.read_artifact(job_id, "analysis") or ""
    jd = store.read_artifact(job_id, "jd") or ""
    cv = store.read_artifact(job_id, "cv")
    cover = store.read_artifact(job_id, "cover_letter")
    personal = store.read_artifact(job_id, "personal_letter")
    master = store.read_profile("cv_master") or ""

    sec = _sections(analysis)
    return ReviewPayload(
        id=job_id, company=job["company"], role=job["role"], location=job.get("location"),
        status=job["status"], match_score=job.get("match_score"),
        company_score=scoring.company_score(analysis),
        cv_score_before=scoring.coverage_score(jd, master) if jd else None,
        cv_score_after=scoring.coverage_score(jd, cv) if (jd and cv) else None,
        positioning_mode=job.get("positioning_mode"), positioning_why=job.get("positioning_why"),
        truth_audit=job.get("truth_audit"),
        job_summary=_pick(sec, "rationale", "summary", "overview"),
        company_summary=_pick(sec, "company"),
        matches=_matches(sec),
        lacking=_list_items(_pick(sec, "gap", "lacking", "risk", "concern")),
        claims=_claims(cv or "", master),
        artifacts={"cv": cv, "cover_letter": cover, "personal_letter": personal},
    )


@router.get("/jobs/{job_id}/artifacts/{kind}")
def artifact(job_id: str, kind: str, conn=Depends(get_conn)) -> dict:
    content = store.read_artifact(job_id, kind)
    if content is None:
        raise HTTPException(status_code=404, detail="artifact not found")
    return {"job_id": job_id, "kind": kind, "content": content}
