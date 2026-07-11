"""Tests for sources.parse.parse_linkedin_title.

Expected `(title, company, parse_status)` tuples are hand-derived from the spec rule in
.planning/LINKEDIN-DORK-PLAN.md Slice 3 (strip trailing " | LinkedIn", split remaining on the
LAST " - "), NOT recomputed from the implementation — same literal-independence discipline as
tests/test_slug.py and tests/test_discovery.py. Fixtures under tests/fixtures/cse_snippets/ are
synthetic best-guess Google CSE `items[]` entries (title/snippet/link) — see plan risk R1; they
are marked `_comment: "SYNTHETIC — verify against a live CSE response once GOOGLE_CSE_KEY
lands"` and must be re-verified once real CSE keys land.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from hypothesis import given, strategies as st

from sources.parse import parse_linkedin_title

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "cse_snippets"


def _fixture_title(name: str) -> str:
    data = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    return data["title"]


# (raw title text, expected (title, company, parse_status)) — each worked out by hand from the
# spec, independent of parse.py's own logic.
FIXTURE_CASES = [
    pytest.param(
        _fixture_title("happy_path.json"),
        ("Senior Backend Engineer", "Acme Corp", "ok"),
        id="happy_path",
    ),
    pytest.param(
        _fixture_title("dashed_job_title.json"),
        ("Senior Engineer - AI Platform", "Acme", "ok"),
        id="dashed_job_title",
    ),
    pytest.param(
        _fixture_title("missing_separator.json"),
        ("Senior Machine Learning Engineer", None, "needs_review"),
        id="missing_separator",
    ),
    pytest.param(
        _fixture_title("missing_suffix.json"),
        ("Senior Engineer", "Acme Corp", "needs_review"),
        id="missing_suffix",
    ),
    pytest.param(
        _fixture_title("truncated.json"),
        (
            "Senior Machine Learning Engineer",
            "Acme Corporation Internatio...",
            "needs_review",
        ),
        id="truncated",
    ),
    pytest.param(
        _fixture_title("empty_title.json"),
        (None, None, "needs_review"),
        id="empty_title_fixture",
    ),
]


@pytest.mark.parametrize("raw,expected", FIXTURE_CASES)
def test_parse_linkedin_title_fixture_cases(raw, expected):
    assert parse_linkedin_title(raw) == expected


# Inline literal cases covering edge shapes not carried by a fixture file.
INLINE_CASES = [
    # whitespace-only input
    ("   ", (None, None, "needs_review")),
    # suffix present but truncated BEFORE the suffix (Google cut the company mid-token)
    (
        "Senior Engineer - Acme Corp Internatio... | LinkedIn",
        ("Senior Engineer", "Acme Corp Internatio...", "needs_review"),
    ),
    # separator present but nothing before it. Splitting on the last " - " before any stripping
    # correctly recovers company="Acme" with no title, per spec (needs_review because title is
    # empty, not because the separator was destroyed).
    (" - Acme | LinkedIn", (None, "Acme", "needs_review")),
    # separator present but nothing after it. Splitting on the last " - " before any stripping
    # correctly recovers title="Senior Engineer" with no company.
    ("Senior Engineer -  | LinkedIn", ("Senior Engineer", None, "needs_review")),
    # suffix appears twice — the last is still the real suffix boundary for stripping, but an
    # embedded " | LinkedIn" left over in the core (inside what would otherwise be `company`) is
    # a signal the split isn't trustworthy, so this downgrades to needs_review rather than ok
    # even though title/company both come out non-empty.
    ("Role - Company | LinkedIn | LinkedIn", ("Role", "Company | LinkedIn", "needs_review")),
]


@pytest.mark.parametrize("raw,expected", INLINE_CASES)
def test_parse_linkedin_title_inline_cases(raw, expected):
    assert parse_linkedin_title(raw) == expected


@given(st.text())
def test_parse_never_raises_and_returns_valid_shape(raw):
    result = parse_linkedin_title(raw)
    assert isinstance(result, tuple)
    assert len(result) == 3
    title, company, status = result
    assert status in ("ok", "needs_review")
    assert title is None or isinstance(title, str)
    assert company is None or isinstance(company, str)
