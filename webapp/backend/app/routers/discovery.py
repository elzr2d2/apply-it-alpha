"""Discovery / intake (Stage 7). NL intake parse (heuristic), suggest over KNOWN leads, and the
read-only dork-query builder. No scraping — JD text is human-pasted (invariant 7)."""
from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException
from urllib.parse import quote_plus

from ..deps import get_conn
from ..models import IntakeFilter, IntakeParseRequest, SuggestRequest
from ..services import scoring, store
from ..vendor import discovery

router = APIRouter(prefix="/api", tags=["discovery"])

_REMOTE = {"remote": "remote", "hybrid": "hybrid", "onsite": "onsite", "on-site": "onsite",
           "on site": "onsite"}
_KNOWN_COUNTRIES = {"israel", "usa", "united states", "uk", "germany", "canada",
                    "france", "netherlands", "spain", "poland", "portugal", "ireland"}


@router.post("/intake/parse", response_model=IntakeFilter)
def intake_parse(body: IntakeParseRequest, conn=Depends(get_conn)) -> IntakeFilter:
    """Heuristic NL → structured filter (deterministic; labelled as such — no fabrication).

    In `--live` a backend agent would replace this; the POC keeps it rule-based and honest.
    """
    text = body.text or ""
    low = text.lower()

    remote = next((v for k, v in _REMOTE.items() if k in low), None)
    m_score = re.search(r"(?:score|match|above|over)\D{0,6}(\d{2,3})", low)
    min_score = int(m_score.group(1)) if m_score else None

    country = next((c for c in _KNOWN_COUNTRIES if c in low), None)
    m_city = re.search(r"\bin ([A-Z][a-zA-Z]+(?: [A-Z][a-zA-Z]+)?)", text)
    city = m_city.group(1) if m_city else None

    m_title = re.search(r"([A-Za-z/ ]*\b(?:engineer|scientist|developer|manager|lead|analyst)s?)", low)
    title = m_title.group(1).strip() if m_title else None
    if title:  # strip a leading work-mode word so it doesn't pollute the role title
        title = re.sub(r"^(remote|hybrid|onsite|on-site)\s+", "", title).strip() or None

    dealbreakers = re.findall(r"(?:no|not|avoid|without|except)\s+([a-z][a-z0-9+#.\- ]{2,20})", low)
    skill_hint = [t for t in scoring._terms(text)
                  if t in {"python", "fastapi", "react", "llm", "genai", "agentic", "ml",
                           "typescript", "kubernetes", "docker", "sql", "aws", "nlp"}]

    filt = IntakeFilter(title=title, city=city, country=country, remote=remote,
                        min_score=min_score, keywords=sorted(set(skill_hint)),
                        dealbreakers=[d.strip() for d in dealbreakers][:5])
    store.add_chat(conn, "intake", None, "user", text)
    return filt


@router.post("/intake/suggest")
def intake_suggest(body: SuggestRequest, conn=Depends(get_conn)) -> list[dict]:
    """Rank ALREADY-KNOWN leads against the filter. Deterministic; does not scrape."""
    f = body.filter
    out = []
    for job in store.list_jobs(conn):
        if f.min_score and (job.get("match_score") or 0) < f.min_score:
            continue
        hay = f"{job.get('role','')} {job.get('company','')} {job.get('location','')}".lower()
        score = job.get("match_score") or 0
        if f.title and f.title.split()[-1] in hay:
            score += 5
        if f.keywords:
            jd = store.read_artifact(job["id"], "jd") or ""
            score += sum(3 for k in f.keywords if k in jd.lower())
        out.append({"id": job["id"], "company": job["company"], "role": job["role"],
                    "match_score": job.get("match_score"), "rank_score": score,
                    "status": job["status"]})
    out.sort(key=lambda x: x["rank_score"], reverse=True)
    return out


@router.get("/discover")
def discover(mode: str, geo: str | None = "Israel", company: str | None = None) -> dict:
    geo_val = None if geo == "none" else geo
    try:
        queries = discovery.generate_dorks(mode, geo_val, [company] if company else None)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    links = [f"https://www.google.com/search?q={quote_plus(q)}" for q in queries]
    return {"mode": mode, "queries": queries, "links": links}
