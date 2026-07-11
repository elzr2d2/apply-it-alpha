"""Pydantic data model for jobs (used for validation; scripts also work without it)."""
from __future__ import annotations
from datetime import date
from typing import Optional
from pydantic import BaseModel, Field

STATUSES = ["found", "to_apply", "applied", "waiting", "hr_contacted",
            "interview", "offer", "rejected", "follow_up_needed", "skipped"]

class StatusEvent(BaseModel):
    status: str
    date: str

class Job(BaseModel):
    id: str
    company: str
    role: str
    source: str = ""
    url: str = ""
    date_found: str = Field(default_factory=lambda: date.today().isoformat())
    match_score: Optional[int] = None
    decision: Optional[str] = None  # apply | maybe | skip
    positioning_mode: Optional[str] = None
    positioning_confidence: Optional[float] = None
    positioning_runner_up: Optional[str] = None
    positioning_why: Optional[str] = None
    status: str = "found"
    status_history: list[StatusEvent] = Field(default_factory=list)
    next_action: str = ""
    next_action_date: Optional[str] = None
    notes: str = ""
    files: dict = Field(default_factory=dict)
