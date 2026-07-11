"""Tests for scripts/sources/base.py, registry.py, greenhouse.py, comeet.py.

No network, no filesystem — pure URL-string parsing. Expected values are hand-derived from
.planning/LINKEDIN-DORK-PLAN.md (Slice 2) and the real greenhouse URLs already tracked in
data/jobs.json, never recomputed from the implementation (see tests/test_discovery.py:1-6).
"""
from __future__ import annotations

import pytest

import inspect

from sources import comeet, greenhouse, registry
from sources.base import Lead, SearchAdapter

# --- greenhouse --------------------------------------------------------------

# Real example, already tracked in data/jobs.json.
_REAL_JOB_BOARDS_URL = "https://job-boards.greenhouse.io/acme-co/jobs/8486825002"
_REAL_BOARDS_URL = "https://job-boards.greenhouse.io/globex/jobs/7556263"


def test_greenhouse_job_boards_host_parses_company_and_blank_title():
    lead = greenhouse.parse_url(_REAL_JOB_BOARDS_URL)
    assert lead == {"title": "", "company": "acme-co", "source_url": _REAL_JOB_BOARDS_URL}


def test_greenhouse_second_real_url_parses_company():
    lead = greenhouse.parse_url(_REAL_BOARDS_URL)
    assert lead == {"title": "", "company": "globex", "source_url": _REAL_BOARDS_URL}


def test_greenhouse_legacy_boards_host_also_parses():
    url = "https://boards.greenhouse.io/acme-corp/jobs/1234567"
    lead = greenhouse.parse_url(url)
    assert lead == {"title": "", "company": "acme-corp", "source_url": url}


def test_greenhouse_never_fabricates_a_title():
    # Truthfulness Law: a Greenhouse URL alone never carries the job title.
    lead = greenhouse.parse_url(_REAL_JOB_BOARDS_URL)
    assert lead["title"] == ""


@pytest.mark.parametrize(
    "url",
    [
        "https://boards.greenhouse.io/acme-corp/jobs/",  # no numeric id
        "https://boards.greenhouse.io/acme-corp/departments/eng",  # wrong path shape
        "https://example.com/acme-corp/jobs/1234567",  # wrong host
        "https://jobs.lever.co/acme-corp/jobs/1234567",  # unrelated ATS host
    ],
)
def test_greenhouse_non_matching_url_returns_none(url):
    assert greenhouse.parse_url(url) is None


# --- comeet ------------------------------------------------------------------

# Synthetic example following the documented shape (plan Slice 2); no real comeet.com URL is
# currently tracked in data/jobs.json.
_COMEET_URL = "https://www.comeet.com/jobs/acme-corp/B3.005/software-engineer/07.abc"


def test_comeet_parses_company_and_deslugged_lowercase_title():
    lead = comeet.parse_url(_COMEET_URL)
    assert lead == {
        "title": "software engineer",
        "company": "acme-corp",
        "source_url": _COMEET_URL,
    }


def test_comeet_deslugging_is_purely_mechanical_hyphen_to_space():
    lead = comeet.parse_url(
        "https://www.comeet.com/jobs/acme-corp/B3.005/senior-backend-engineer/07.abc"
    )
    assert lead["title"] == "senior backend engineer"


@pytest.mark.parametrize(
    "url",
    [
        "https://www.comeet.com/jobs/acme-corp/B3.005/software-engineer",  # missing pos-uid
        "https://www.comeet.com/careers/acme-corp/B3.005/software-engineer/07.abc",  # wrong path
        "https://example.com/jobs/acme-corp/B3.005/software-engineer/07.abc",  # wrong host
        "https://fakecomeet.com/jobs/acme-corp/B3.005/software-engineer/07.abc",  # lookalike host
        "https://comeet.com.evil.io/jobs/acme-corp/B3.005/software-engineer/07.abc",  # lookalike host
    ],
)
def test_comeet_non_matching_url_returns_none(url):
    assert comeet.parse_url(url) is None


# --- base.Lead shape -----------------------------------------------------------


def test_lead_is_a_plain_dict_with_the_three_documented_keys():
    lead: Lead = {"title": "AI Engineer", "company": "Acme", "source_url": "https://x"}
    assert set(lead) == {"title", "company", "source_url"}


def test_search_adapter_protocol_declares_jobs_json_path():
    # The registered linkedin_dork.search requires `jobs_json_path` as a keyword-only argument
    # with no default; the Protocol contract must declare it too, or a generic caller dispatching
    # through the Protocol-documented signature gets a TypeError at call time.
    params = inspect.signature(SearchAdapter.search).parameters
    assert "jobs_json_path" in params
    assert params["jobs_json_path"].kind == inspect.Parameter.KEYWORD_ONLY


# --- registry ------------------------------------------------------------------


def test_registry_names_includes_all_three_slice_adapters():
    assert {"greenhouse", "comeet", "linkedin_dork"} <= set(registry.names())


def test_registry_get_returns_the_greenhouse_module_and_it_parses():
    adapter = registry.get("greenhouse")
    assert adapter.parse_url(_REAL_JOB_BOARDS_URL) == {
        "title": "",
        "company": "acme-co",
        "source_url": _REAL_JOB_BOARDS_URL,
    }


def test_registry_get_returns_the_comeet_module_and_it_parses():
    adapter = registry.get("comeet")
    assert adapter.parse_url(_COMEET_URL)["company"] == "acme-corp"


def test_registry_get_unknown_name_raises_keyerror():
    with pytest.raises(KeyError):
        registry.get("indeed")


def test_registry_register_overwrites_prior_registration():
    sentinel = object()
    registry.register("comeet", sentinel)
    try:
        assert registry.get("comeet") is sentinel
    finally:
        registry.register("comeet", comeet)  # restore for any other test in this session
