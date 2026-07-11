#!/usr/bin/env python3
"""Match an email to tracked jobs. Pure, deterministic, no I/O, no AI calls.

This is the tested seam: it narrows a sender/subject/body triple down to RANKED CANDIDATE jobs.
It never decides on its own — the calling agent (inbox-scanner) reasons over the candidates using
the full email content to pick or reject a match. Under-matching (returning fewer/no candidates)
is safe; over-matching (proposing the wrong job) corrupts the tracker's audit trail, so this stays
conservative and returns an empty list on low confidence.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Score thresholds and weights are deliberately simple and inspectable — no ML, no fuzzy magic.
COMPANY_WEIGHT = 2
ROLE_WEIGHT = 1
MIN_SCORE = COMPANY_WEIGHT  # require at least a full company-token match to propose anything


def slug(s: str) -> str:
    """Identical to add_job.slug(): lowercase, non-alphanumeric runs -> single '-', stripped ends."""
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


@dataclass(frozen=True)
class Match:
    """A ranked candidate job for an email. `score` is only meaningful relative to other
    candidates in the same call — it is not a probability or a confidence percentage."""
    job_id: str
    company: str
    role: str
    score: int


def _tokens(slugged: str) -> set[str]:
    """Split a slug into its hyphen-separated tokens, dropping tokens too short to be meaningful
    (single letters/digits cause noisy false positives, e.g. slug 'a' matching anything)."""
    return {t for t in slugged.split("-") if len(t) >= 3}


def match_job(sender: str, subject: str, body: str, jobs: list[dict]) -> list["Match"]:
    """Return jobs ranked by how well they match this email, most likely first.

    Returns an empty list when no job clears the confidence bar (a full company-name token
    match). Never guesses from a lone role keyword or a short/common substring alone.
    """
    haystack = slug(f"{sender} {subject} {body}")
    hay_tokens = _tokens(haystack)

    candidates: list[Match] = []
    for job in jobs:
        company = job.get("company", "")
        role = job.get("role", "")
        company_tokens = _tokens(slug(company))
        role_tokens = _tokens(slug(role))

        if not company_tokens:
            continue  # nothing meaningful to match on for this job

        company_hits = company_tokens & hay_tokens
        if company_hits != company_tokens:
            continue  # require the WHOLE company name to appear, not just one of several tokens

        score = COMPANY_WEIGHT * len(company_hits)
        role_hits = role_tokens & hay_tokens
        score += ROLE_WEIGHT * len(role_hits)

        if score >= MIN_SCORE:
            candidates.append(Match(job_id=job["id"], company=company, role=role, score=score))

    candidates.sort(key=lambda m: m.score, reverse=True)
    return candidates


def _main(argv: list[str] | None = None) -> int:
    """Thin CLI: print ranked candidate jobs for an email as JSON. Mirrors discovery.py's shape."""
    import argparse
    import sys

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        description="Print ranked candidate jobs (from data/jobs.json) matching an email. "
                    "Deterministic narrowing only — the caller decides the final match.")
    parser.add_argument("--from", dest="sender", required=True, help="email 'From' header")
    parser.add_argument("--subject", default="", help="email subject")
    parser.add_argument("--body", default="", help="email body text")
    args = parser.parse_args(argv)

    p = ROOT / "data" / "jobs.json"
    jobs = json.loads(p.read_text()) if p.exists() and p.read_text().strip() else []

    results = match_job(sender=args.sender, subject=args.subject, body=args.body, jobs=jobs)
    print(json.dumps([m.__dict__ for m in results], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
