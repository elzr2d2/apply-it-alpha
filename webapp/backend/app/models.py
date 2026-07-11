"""Pydantic v2 schemas for the web app API (request + response shapes).

Extends the on-disk `scripts/model.py:Job` shape with net-new fields (location, structured
truth_audit, cv scores, company_score) and adds the net-new entities (revisions, diffs, claims,
chat, intake filters). See ADR-0006 §4/§5.
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

STATUSES = [
    "found", "to_apply", "applied", "waiting", "hr_contacted",
    "interview", "offer", "rejected", "follow_up_needed", "skipped",
]

ArtifactKind = Literal["cv", "cover_letter", "personal_letter"]

# ---- board -----------------------------------------------------------------

class DocReadiness(BaseModel):
    analysis: bool = False
    cv: bool = False
    audit: bool = False   # truth_audit == PASS
    letter: bool = False
    approved: bool = False


class BoardJob(BaseModel):
    id: str
    company: str
    role: str
    location: Optional[str] = None
    match_score: Optional[int] = None
    decision: Optional[str] = None
    status: str
    column: str                       # derived kanban column
    next_action: str = ""
    next_action_date: Optional[str] = None
    readiness: DocReadiness = Field(default_factory=DocReadiness)
    truth_audit: Optional[str] = None


class StatusUpdate(BaseModel):
    status: str
    next: str = ""
    date: Optional[str] = None


# ---- review ----------------------------------------------------------------

class Claim(BaseModel):
    claim_text: str
    master_cv_lines: str = ""
    verdict: Literal["supported", "unsupported"] = "supported"


class ReviewPayload(BaseModel):
    id: str
    company: str
    role: str
    location: Optional[str] = None
    status: str
    match_score: Optional[int] = None
    company_score: Optional[int] = None
    cv_score_before: Optional[int] = None
    cv_score_after: Optional[int] = None
    positioning_mode: Optional[str] = None
    positioning_why: Optional[str] = None
    truth_audit: Optional[str] = None
    job_summary: str = ""
    company_summary: str = ""
    matches: list[str] = Field(default_factory=list)
    lacking: list[str] = Field(default_factory=list)
    claims: list[Claim] = Field(default_factory=list)
    artifacts: dict[str, Optional[str]] = Field(default_factory=dict)  # kind -> markdown


# ---- revisions + diffs -----------------------------------------------------

class Revision(BaseModel):
    id: int
    job_id: str
    kind: str
    rev_no: int
    content_md: str
    created_at: Optional[str] = None
    origin: str = "manual"
    truth_audit: Optional[str] = None
    applied: bool = False


class DiffOp(BaseModel):
    op: Literal["equal", "add", "del", "rewrite"]
    before: str = ""
    after: str = ""


class DiffResult(BaseModel):
    job_id: str
    kind: str
    from_rev: Optional[int] = None
    to_rev: Optional[int] = None
    ops: list[DiffOp]
    added: int = 0
    removed: int = 0
    rewritten: int = 0


# ---- chat / adjust ---------------------------------------------------------

class AdjustRequest(BaseModel):
    message: str


class ChatMessage(BaseModel):
    role: str
    text: str


# ---- intake ----------------------------------------------------------------

class IntakeParseRequest(BaseModel):
    text: str


class IntakeFilter(BaseModel):
    title: Optional[str] = None
    city: Optional[str] = None
    region: Optional[str] = None
    country: Optional[str] = None
    remote: Optional[str] = None
    min_score: Optional[int] = None
    keywords: list[str] = Field(default_factory=list)
    dealbreakers: list[str] = Field(default_factory=list)


class SuggestRequest(BaseModel):
    filter: IntakeFilter


class CreateJobRequest(BaseModel):
    company: str
    role: str
    url: str = ""
    source: str = "intake"
    jd_text: str = ""
    location: Optional[str] = None


# ---- profile ---------------------------------------------------------------

class CvStageRequest(BaseModel):
    content: str


class CvCommitRequest(BaseModel):
    confirmed: bool = False
