"""Tests for scripts/sources/linkedin_dork.py — the CSE search adapter.

No network: every test injects a fake `get_json` callable and asserts that fake is the only
HTTP path ever exercised (it records every call it receives). All db/jobs.json fixtures live
under tmp_path; no test touches real data/. Expected literals are hand-derived from
.planning/LINKEDIN-DORK-PLAN.md Slice 4, not recomputed from the implementation.
"""
from __future__ import annotations

import json
from pathlib import Path

from sources import linkedin_dork, store

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "cse_snippets"


def _fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _migrated(db_path):
    conn = store.connect(db_path)
    store.migrate(conn)
    return conn


def _write_jobs_json(tmp_path, urls):
    p = tmp_path / "jobs.json"
    jobs = [{"id": f"job-{i}", "url": u} for i, u in enumerate(urls)]
    p.write_text(json.dumps(jobs))
    return p


class FakeHttp:
    """Records every call it receives (url, params) and dispatches a canned response by the
    query text (`params["q"]`) — the single mock seam under test (plan Slice 4).
    """

    def __init__(self, responses: dict[str, dict]):
        self.responses = responses
        self.calls: list[tuple[str, dict]] = []

    def __call__(self, url: str, params: dict) -> dict:
        self.calls.append((url, dict(params)))
        return self.responses.get(params["q"], {"items": []})


MAIN_QUERY = "AI Engineer Tel Aviv site:linkedin.com/jobs/view"


def _search(conn, http, jobs_json_path, keywords="AI Engineer", location="Tel Aviv", quota=100):
    return linkedin_dork.search(
        keywords,
        location,
        conn=conn,
        http=http,
        key="test-key",
        cx="test-cx",
        quota=quota,
        jobs_json_path=jobs_json_path,
    )


# --- happy path ---------------------------------------------------------------


def test_happy_path_records_rows_with_resolved_domains(tmp_path):
    conn = _migrated(tmp_path / "sources.db")
    jobs_json = _write_jobs_json(tmp_path, [])

    happy = _fixture("happy_path.json")
    http = FakeHttp(
        {
            MAIN_QUERY: {"items": [happy]},
            '"Acme Corp" careers site': {
                "items": [{"link": "https://acme.com/careers/123"}]
            },
        }
    )

    rows = _search(conn, http, jobs_json)

    assert rows == [
        {
            "title": "Senior Backend Engineer",
            "company": "Acme Corp",
            "source_url": "linkedin.com/jobs/view/3812345678",
            "parse_status": "ok",
        }
    ]
    row = conn.execute(
        "SELECT title, company, source_url, resolved_domain, parse_status"
        " FROM linkedin_dork_results"
    ).fetchone()
    assert row == (
        "Senior Backend Engineer",
        "Acme Corp",
        "linkedin.com/jobs/view/3812345678",
        "acme.com",
        "ok",
    )
    # Every HTTP call went through the injected fake, and only to the CSE endpoint.
    assert len(http.calls) == 2
    assert all(url == linkedin_dork.CSE_ENDPOINT for url, _ in http.calls)
    assert store.cache_get_domain(conn, "Acme Corp") == "acme.com"


# --- quota exhaustion ----------------------------------------------------------


def test_quota_hit_enqueues_query_and_returns_gracefully(tmp_path):
    conn = _migrated(tmp_path / "sources.db")
    jobs_json = _write_jobs_json(tmp_path, [])
    http = FakeHttp({})

    rows = _search(conn, http, jobs_json, quota=0)

    assert rows == []
    assert http.calls == []  # quota exhaustion never even reaches the network seam
    assert store.drain(conn) == [MAIN_QUERY]


# --- domain cache -------------------------------------------------------------


def test_domain_cache_hit_avoids_second_call(tmp_path):
    conn = _migrated(tmp_path / "sources.db")
    jobs_json = _write_jobs_json(tmp_path, [])
    store.cache_put_domain(conn, "Acme Corp", "acme.com")

    happy = _fixture("happy_path.json")
    http = FakeHttp({MAIN_QUERY: {"items": [happy]}})

    rows = _search(conn, http, jobs_json)

    assert rows[0]["source_url"] == "linkedin.com/jobs/view/3812345678"
    assert len(http.calls) == 1  # only the main search query, no domain-resolution call
    row = conn.execute("SELECT resolved_domain FROM linkedin_dork_results").fetchone()
    assert row == ("acme.com",)


def test_domain_cache_miss_spends_one_and_filters_banned_hosts(tmp_path):
    conn = _migrated(tmp_path / "sources.db")
    jobs_json = _write_jobs_json(tmp_path, [])

    happy = _fixture("happy_path.json")
    http = FakeHttp(
        {
            MAIN_QUERY: {"items": [happy]},
            '"Acme Corp" careers site': {
                "items": [
                    {"link": "https://www.linkedin.com/company/acme"},
                    {"link": "https://www.indeed.com/cmp/Acme"},
                    {"link": "https://acme.com/careers"},
                ]
            },
        }
    )

    rows = _search(conn, http, jobs_json)

    assert rows[0]["source_url"] == "linkedin.com/jobs/view/3812345678"
    assert len(http.calls) == 2
    assert store.cache_get_domain(conn, "Acme Corp") == "acme.com"


# --- dedup ----------------------------------------------------------------------


def test_dedup_skips_already_tracked_url(tmp_path):
    conn = _migrated(tmp_path / "sources.db")
    jobs_json = _write_jobs_json(tmp_path, ["https://www.linkedin.com/jobs/view/3812345678"])

    happy = _fixture("happy_path.json")
    http = FakeHttp({MAIN_QUERY: {"items": [happy]}})

    rows = _search(conn, http, jobs_json)

    assert rows == []
    count = conn.execute("SELECT COUNT(*) FROM linkedin_dork_results").fetchone()[0]
    assert count == 0
    # Skipped before domain resolution — only the main search call happened.
    assert len(http.calls) == 1


# --- needs_review is still recorded ---------------------------------------------


def test_domain_resolution_quota_exhaustion_leaves_resolved_domain_null_and_continues(tmp_path):
    # Plan risk R3 / ADR-0004 §3: quota exhaustion during domain resolution is a graceful no-op
    # — resolved_domain stays NULL, nothing is enqueued (only the main query gets that treatment
    # on exhaustion), and no exception is raised.
    conn = _migrated(tmp_path / "sources.db")
    jobs_json = _write_jobs_json(tmp_path, [])

    happy = _fixture("happy_path.json")
    http = FakeHttp({MAIN_QUERY: {"items": [happy]}})

    rows = _search(conn, http, jobs_json, quota=1)

    assert rows[0]["parse_status"] == "ok"
    assert len(http.calls) == 1  # only the main query — domain resolution never spent quota
    row = conn.execute("SELECT resolved_domain FROM linkedin_dork_results").fetchone()
    assert row == (None,)
    assert store.drain(conn) == []  # domain-resolution exhaustion is never enqueued


def test_domain_query_strips_double_quotes_from_a_hostile_company_name(tmp_path):
    # `company` comes from parsing an attacker-authorable LinkedIn title; an embedded `"` must
    # not be able to close the quoted phrase and inject a live search operator.
    conn = _migrated(tmp_path / "sources.db")
    jobs_json = _write_jobs_json(tmp_path, [])

    hostile_item = {
        "title": 'Engineer - Acme" site:attacker.io " | LinkedIn',
        "link": "https://www.linkedin.com/jobs/view/9990001",
    }
    http = FakeHttp(
        {
            MAIN_QUERY: {"items": [hostile_item]},
            '"Acme site:attacker.io " careers site': {
                "items": [{"link": "https://acme.com/careers"}]
            },
        }
    )

    _search(conn, http, jobs_json)

    assert len(http.calls) == 2
    _, second_params = http.calls[1]
    # Only the two wrapping quotes the query builder itself adds remain — the injected quote
    # inside `company` was stripped, so `site:attacker.io` can't close the phrase early.
    assert second_params["q"] == '"Acme site:attacker.io " careers site'
    assert second_params["q"].count('"') == 2


def test_domain_resolution_ignores_a_banned_host_with_an_explicit_port(tmp_path):
    # A banned job-board host with an explicit port must still be filtered — `.hostname` (not
    # `.netloc`) strips the port before the banned-host check.
    conn = _migrated(tmp_path / "sources.db")
    jobs_json = _write_jobs_json(tmp_path, [])

    happy = _fixture("happy_path.json")
    http = FakeHttp(
        {
            MAIN_QUERY: {"items": [happy]},
            '"Acme Corp" careers site': {
                "items": [
                    {"link": "https://www.linkedin.com:443/company/acme"},
                    {"link": "https://acme.com/careers"},
                ]
            },
        }
    )

    _search(conn, http, jobs_json)

    assert store.cache_get_domain(conn, "Acme Corp") == "acme.com"


def test_missing_link_items_are_all_recorded_as_needs_review_never_dropped(tmp_path):
    # A CSE item with no `link` must not be dedup-collided against a prior linkless item (both
    # would normalize to the same empty source_url) and must never be recorded as "ok" (a lead
    # with no URL is never a confident parse).
    conn = _migrated(tmp_path / "sources.db")
    jobs_json = _write_jobs_json(tmp_path, [])

    item_a = {"title": "Role A - CompA | LinkedIn"}  # no "link" key at all
    item_b = {"title": "Role B - CompB | LinkedIn", "link": ""}  # empty link
    http = FakeHttp({MAIN_QUERY: {"items": [item_a, item_b]}})

    rows = _search(conn, http, jobs_json)

    assert len(rows) == 2
    assert all(row["parse_status"] == "needs_review" for row in rows)
    assert all(row["source_url"] == "" for row in rows)
    count = conn.execute("SELECT COUNT(*) FROM linkedin_dork_results").fetchone()[0]
    assert count == 2


def test_needs_review_snippet_still_recorded(tmp_path):
    conn = _migrated(tmp_path / "sources.db")
    jobs_json = _write_jobs_json(tmp_path, [])

    missing_separator = _fixture("missing_separator.json")
    http = FakeHttp({MAIN_QUERY: {"items": [missing_separator]}})

    rows = _search(conn, http, jobs_json)

    assert rows == [
        {
            "title": "Senior Machine Learning Engineer",
            "company": "",
            "source_url": "linkedin.com/jobs/view/3812345700",
            "parse_status": "needs_review",
        }
    ]
    row = conn.execute(
        "SELECT title, company, resolved_domain, parse_status FROM linkedin_dork_results"
    ).fetchone()
    assert row == ("Senior Machine Learning Engineer", "", None, "needs_review")
    # No company parsed -> no domain-resolution call attempted.
    assert len(http.calls) == 1
