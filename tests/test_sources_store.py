"""Tests for scripts/sources/store.py — SQLite store, quota, domain cache, dedup.

All db files and jobs.json fixtures live under tmp_path; no test touches real data/. Expected
values are hand-derived from .planning/LINKEDIN-DORK-PLAN.md, not recomputed from the
implementation.
"""
from __future__ import annotations

import json

import pytest

from sources import store

LEAD = {"title": "AI Engineer", "company": "Acme", "source_url": "https://www.linkedin.com/jobs/view/123456"}


def _migrated(db_path):
    conn = store.connect(db_path)
    store.migrate(conn)
    return conn


# --- migrate ---------------------------------------------------------------

def test_migrate_twice_is_safe(tmp_path):
    conn = _migrated(tmp_path / "sources.db")
    store.migrate(conn)  # second call must not raise
    tables = {
        row[0]
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    }
    assert {
        "linkedin_dork_results",
        "company_domains",
        "quota_counter",
        "pending_searches",
        "render_counter",
    } <= tables


# --- quota -------------------------------------------------------------------

def test_quota_persists_across_a_fresh_connect(tmp_path):
    db_path = tmp_path / "sources.db"
    conn = _migrated(db_path)
    assert store.spend_quota(conn, "2026-07-05", limit=100, n=3) is True
    conn.close()

    reopened = store.connect(db_path)
    assert store.quota_used(reopened, "2026-07-05") == 3


def test_spend_quota_refuses_past_limit_and_leaves_counter_untouched(tmp_path):
    conn = _migrated(tmp_path / "sources.db")
    assert store.spend_quota(conn, "2026-07-05", limit=5, n=5) is True
    assert store.spend_quota(conn, "2026-07-05", limit=5, n=1) is False
    assert store.quota_used(conn, "2026-07-05") == 5


def test_quota_rollover_to_a_new_day_resets_remaining(tmp_path):
    conn = _migrated(tmp_path / "sources.db")
    store.spend_quota(conn, "2026-07-05", limit=100, n=100)
    assert store.quota_used(conn, "2026-07-05") == 100
    assert store.quota_used(conn, "2026-07-06") == 0
    assert store.spend_quota(conn, "2026-07-06", limit=100, n=1) is True


def test_local_iso_date_matches_todays_date_format():
    day = store.local_iso_date()
    assert len(day) == 10 and day[4] == "-" and day[7] == "-"


# --- render counter (ADR-0005) ------------------------------------------------

def test_render_used_persists_across_a_fresh_connect(tmp_path):
    db_path = tmp_path / "sources.db"
    conn = _migrated(db_path)
    assert store.spend_render(conn, "2026-07-05", limit=30, n=3) is True
    conn.close()

    reopened = store.connect(db_path)
    assert store.render_used(reopened, "2026-07-05") == 3


def test_spend_render_refuses_past_limit_and_leaves_counter_untouched(tmp_path):
    conn = _migrated(tmp_path / "sources.db")
    assert store.spend_render(conn, "2026-07-05", limit=5, n=5) is True
    assert store.spend_render(conn, "2026-07-05", limit=5, n=1) is False
    assert store.render_used(conn, "2026-07-05") == 5


def test_render_counter_is_independent_per_day(tmp_path):
    conn = _migrated(tmp_path / "sources.db")
    store.spend_render(conn, "2026-07-05", limit=30, n=30)
    assert store.render_used(conn, "2026-07-05") == 30
    assert store.render_used(conn, "2026-07-06") == 0
    assert store.spend_render(conn, "2026-07-06", limit=30, n=1) is True


def test_render_counter_is_independent_from_quota_counter(tmp_path):
    conn = _migrated(tmp_path / "sources.db")
    store.spend_quota(conn, "2026-07-05", limit=100, n=100)
    assert store.render_used(conn, "2026-07-05") == 0
    store.spend_render(conn, "2026-07-05", limit=30, n=30)
    assert store.quota_used(conn, "2026-07-05") == 100
    assert store.render_used(conn, "2026-07-05") == 30


# --- domain cache --------------------------------------------------------------

def test_cache_domain_miss_returns_none(tmp_path):
    conn = _migrated(tmp_path / "sources.db")
    assert store.cache_get_domain(conn, "Acme") is None


def test_cache_domain_hit_after_put(tmp_path):
    conn = _migrated(tmp_path / "sources.db")
    store.cache_put_domain(conn, "Acme", "acme.com")
    assert store.cache_get_domain(conn, "Acme") == "acme.com"


def test_cache_put_domain_overwrites_prior_entry(tmp_path):
    conn = _migrated(tmp_path / "sources.db")
    store.cache_put_domain(conn, "Acme", "old-acme.com")
    store.cache_put_domain(conn, "Acme", "acme.com")
    assert store.cache_get_domain(conn, "Acme") == "acme.com"


# --- pending queue -----------------------------------------------------------

def test_enqueue_then_drain_returns_fifo_and_empties_queue(tmp_path):
    conn = _migrated(tmp_path / "sources.db")
    store.enqueue(conn, "query one")
    store.enqueue(conn, "query two")
    assert store.drain(conn) == ["query one", "query two"]
    assert store.drain(conn) == []


# --- URL normalization (plan risk R5) ---------------------------------------

@pytest.mark.parametrize(
    "url,expected",
    [
        ("https://www.linkedin.com/jobs/view/123456", "linkedin.com/jobs/view/123456"),
        ("https://www.linkedin.com/jobs/view/123456/", "linkedin.com/jobs/view/123456"),
        (
            "https://www.linkedin.com/jobs/view/ai-engineer-at-acme-123456",
            "linkedin.com/jobs/view/123456",
        ),
        (
            "https://www.linkedin.com/jobs/collections/recommended/?currentJobId=123456",
            "linkedin.com/jobs/view/123456",
        ),
        (
            "https://job-boards.greenhouse.io/globex/jobs/7556263",
            "https://job-boards.greenhouse.io/globex/jobs/7556263",
        ),
    ],
)
def test_normalize_linkedin_url_handles_documented_forms(url, expected):
    assert store.normalize_linkedin_url(url) == expected


@pytest.mark.parametrize(
    "url,expected",
    [
        # Case-insensitive host: uppercase/mixed-case LinkedIn hosts must still canonicalize
        # (urlsplit does not lowercase netloc; hostname does).
        ("https://WWW.LinkedIn.com/jobs/view/123456", "linkedin.com/jobs/view/123456"),
        # Scheme-less URL (no "https://"): urlsplit alone would put this whole string in `.path`
        # with an empty `.netloc`, silently defeating dedup (plan risk R5).
        ("www.linkedin.com/jobs/view/123456", "linkedin.com/jobs/view/123456"),
    ],
)
def test_normalize_linkedin_url_handles_case_and_scheme_edge_cases(url, expected):
    assert store.normalize_linkedin_url(url) == expected


@pytest.mark.parametrize(
    "url",
    [
        # Look-alike hosts that merely contain "linkedin.com" as a substring must NOT be
        # canonicalized into the real linkedin.com/jobs/view/{id} space (that would collide with
        # and shadow a genuine LinkedIn job with the same id).
        "https://linkedin.com.evil.io/jobs/view/3812345678",
        "https://notlinkedin.com/jobs/view/3812345678",
        "https://linkedin.community/jobs/view/3812345678",
    ],
)
def test_normalize_linkedin_url_rejects_lookalike_hosts(url):
    assert store.normalize_linkedin_url(url) == url


# --- is_duplicate -------------------------------------------------------------

def _write_jobs_json(tmp_path, urls):
    p = tmp_path / "jobs.json"
    jobs = [{"id": f"job-{i}", "url": u} for i, u in enumerate(urls)]
    p.write_text(json.dumps(jobs))
    return p


def test_is_duplicate_true_against_jobs_json(tmp_path):
    conn = _migrated(tmp_path / "sources.db")
    jobs_json = _write_jobs_json(tmp_path, ["https://www.linkedin.com/jobs/view/123456"])
    assert store.is_duplicate(conn, "https://www.linkedin.com/jobs/view/ai-role-123456", jobs_json) is True


def test_is_duplicate_true_against_recorded_results(tmp_path):
    conn = _migrated(tmp_path / "sources.db")
    jobs_json = _write_jobs_json(tmp_path, [])
    store.record_result(conn, LEAD, query_used="AI Engineer site:linkedin.com/jobs/view", parse_status="ok")
    assert store.is_duplicate(conn, "https://www.linkedin.com/jobs/view/123456?x=1", jobs_json) is True


def test_is_duplicate_false_when_neither_source_matches(tmp_path):
    conn = _migrated(tmp_path / "sources.db")
    jobs_json = _write_jobs_json(tmp_path, ["https://www.linkedin.com/jobs/view/999999"])
    assert store.is_duplicate(conn, "https://www.linkedin.com/jobs/view/123456", jobs_json) is False


def test_is_duplicate_false_against_empty_jobs_json(tmp_path):
    conn = _migrated(tmp_path / "sources.db")
    jobs_json = tmp_path / "jobs.json"  # does not exist
    assert store.is_duplicate(conn, "https://www.linkedin.com/jobs/view/123456", jobs_json) is False


# --- record_result -------------------------------------------------------------

def test_record_result_persists_a_normalized_row(tmp_path):
    conn = _migrated(tmp_path / "sources.db")
    store.record_result(conn, LEAD, query_used="AI Engineer site:linkedin.com/jobs/view", parse_status="ok")
    row = conn.execute(
        "SELECT title, company, source_url, parse_status FROM linkedin_dork_results"
    ).fetchone()
    assert row == ("AI Engineer", "Acme", "linkedin.com/jobs/view/123456", "ok")


def test_record_result_duplicate_source_url_is_silently_skipped(tmp_path):
    conn = _migrated(tmp_path / "sources.db")
    store.record_result(conn, LEAD, query_used="q1", parse_status="ok")
    store.record_result(conn, LEAD, query_used="q2", parse_status="needs_review")
    count = conn.execute("SELECT COUNT(*) FROM linkedin_dork_results").fetchone()[0]
    assert count == 1


def test_record_result_rejects_invalid_parse_status(tmp_path):
    conn = _migrated(tmp_path / "sources.db")
    with pytest.raises(ValueError):
        store.record_result(conn, LEAD, query_used="q1", parse_status="bogus")


def test_record_result_stores_null_not_empty_string_for_a_missing_source_url(tmp_path):
    conn = _migrated(tmp_path / "sources.db")
    lead = {"title": "AI Engineer", "company": "Acme", "source_url": ""}
    store.record_result(conn, lead, query_used="q1", parse_status="needs_review")
    row = conn.execute("SELECT source_url FROM linkedin_dork_results").fetchone()
    assert row == (None,)


def test_record_result_two_missing_source_url_rows_both_persist(tmp_path):
    # SQLite's UNIQUE constraint treats every NULL as distinct, so two linkless leads in the same
    # run must both be recorded — never dropped as a false "duplicate" of an empty-string row.
    conn = _migrated(tmp_path / "sources.db")
    lead_a = {"title": "Role A", "company": "CompA", "source_url": ""}
    lead_b = {"title": "Role B", "company": "CompB", "source_url": ""}
    store.record_result(conn, lead_a, query_used="q1", parse_status="needs_review")
    store.record_result(conn, lead_b, query_used="q1", parse_status="needs_review")
    count = conn.execute("SELECT COUNT(*) FROM linkedin_dork_results").fetchone()[0]
    assert count == 2
