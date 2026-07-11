"""Scoring adapters (ADR-0006 §7). Deterministic, no AI calls.

- `positioning_mode` reuses scripts/positioning.py (the oracle-governed scorer).
- `coverage_score` is a HEURISTIC keyword/section coverage of a CV vs a JD (0-100). It is a
  coverage signal, NOT a truthfulness or fitness guarantee — the truth audit is the gate.
- `company_score` is populated ONLY when source-backed (a Glassdoor-style rating parsed out of
  analysis.md); otherwise None and the UI hides it. Never fabricated.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Optional

from ..vendor import positioning

_STOP = {
    "the", "a", "an", "and", "or", "of", "to", "for", "in", "on", "with", "at", "by", "as",
    "is", "are", "be", "we", "you", "our", "your", "will", "have", "has", "this", "that",
    "from", "into", "than", "then", "but", "not", "can", "all", "any", "who", "how", "what",
    "job", "role", "team", "work", "working", "years", "year", "including", "such", "etc",
}


def positioning_mode(jd_text: str, company: str | None = None) -> Optional[dict]:
    try:
        return positioning.select_positioning_mode(jd_text or "", company)
    except Exception:
        return None


def _terms(text: str) -> list[str]:
    words = re.findall(r"[a-zA-Z][a-zA-Z0-9+#.\-]{2,}", (text or "").lower())
    return [w for w in words if w not in _STOP and not w.isdigit()]


def coverage_score(jd_text: str, cv_text: str, extra_terms: tuple[str, ...] = ()) -> Optional[int]:
    """Fraction of the JD's most-salient terms that appear in the CV, scaled 0-100."""
    jd_counts = Counter(_terms(jd_text))
    for t in extra_terms:
        jd_counts[t.lower()] += 3
    if not jd_counts:
        return None
    salient = [t for t, _ in jd_counts.most_common(40)]
    cv_terms = set(_terms(cv_text))
    hit = sum(1 for t in salient if t in cv_terms)
    return round(100 * hit / len(salient))


_RATING = re.compile(r"(\d(?:\.\d)?)\s*/\s*5")


def company_score(analysis_text: str | None) -> Optional[int]:
    """Parse a Glassdoor-style `x/5` rating out of analysis.md; None if absent (never guess)."""
    if not analysis_text:
        return None
    for line in analysis_text.splitlines():
        if "glassdoor" in line.lower() or "rating" in line.lower():
            m = _RATING.search(line)
            if m:
                return round(float(m.group(1)) / 5 * 100)
    return None
