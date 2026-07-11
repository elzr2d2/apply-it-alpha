"""SQLite store for the LinkedIn dork discovery source. No AI calls, no network.

Thin deep module over `sqlite3`: every function takes an explicit `conn` (or path) — there is
no module-level ROOT or global connection (plan risks R6/R7), so callers/tests fully control
where `data/sources.db` lives and never touch real repo data by accident.

Schema (created idempotently by `migrate()`):
  - linkedin_dork_results(id PK, title, company, source_url UNIQUE, resolved_domain,
    query_used, created_at, parse_status CHECK IN ('ok','needs_review'))
  - company_domains(company TEXT PK, domain, created_at)
  - quota_counter(day TEXT PK, used INTEGER)
  - pending_searches(id PK, query, enqueued_at)
  - render_counter(day TEXT PK, used INTEGER) — ADR-0005 headless-render daily cap; a separate
    resource/table from `quota_counter` (CSE search quota), never shared or summed together.
"""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import date, datetime
from pathlib import Path
from typing import Mapping
from urllib.parse import SplitResult, parse_qs, urlsplit

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS linkedin_dork_results (
    id INTEGER PRIMARY KEY,
    title TEXT,
    company TEXT,
    source_url TEXT UNIQUE,
    resolved_domain TEXT,
    query_used TEXT,
    created_at TEXT,
    parse_status TEXT CHECK (parse_status IN ('ok', 'needs_review'))
);
CREATE TABLE IF NOT EXISTS company_domains (
    company TEXT PRIMARY KEY,
    domain TEXT,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS quota_counter (
    day TEXT PRIMARY KEY,
    used INTEGER
);
CREATE TABLE IF NOT EXISTS pending_searches (
    id INTEGER PRIMARY KEY,
    query TEXT,
    enqueued_at TEXT
);
CREATE TABLE IF NOT EXISTS render_counter (
    day TEXT PRIMARY KEY,
    used INTEGER NOT NULL
);
"""

_LINKEDIN_JOB_ID = re.compile(r"/jobs/view/([^/?#]+)")
_TRAILING_DIGITS = re.compile(r"(\d+)$")
_LINKEDIN_HOST = "linkedin.com"
_LINKEDIN_HOST_SUFFIX = ".linkedin.com"


def connect(db_path: Path | str) -> sqlite3.Connection:
    """Open a sqlite3 connection to `db_path`, creating parent dirs and the db file if needed.

    Callers own the connection lifecycle (call `migrate()` once per fresh connection). No
    module-level global connection — DI so tests can point at `tmp_path` (R6/R7).
    """
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(str(db_path))


def migrate(conn: sqlite3.Connection) -> None:
    """Create all sources tables if they don't already exist. Safe to call every run."""
    conn.executescript(SCHEMA_SQL)
    conn.commit()


def local_iso_date() -> str:
    """Local (machine-clock) ISO date string ('YYYY-MM-DD') used as the quota-day key.

    Google's CSE free-tier quota resets at Pacific midnight; local time is a documented
    approximation, not a guaranteed match to Google's reset boundary (plan risk R2) — do not
    assume this key lines up exactly with Google's own counter reset.
    """
    return date.today().isoformat()


def quota_used(conn: sqlite3.Connection, day: str) -> int:
    """Units already spent for `day`, or 0 if that day has no counter row yet."""
    row = conn.execute("SELECT used FROM quota_counter WHERE day = ?", (day,)).fetchone()
    return row[0] if row else 0


def spend_quota(conn: sqlite3.Connection, day: str, limit: int, n: int = 1) -> bool:
    """Try to spend `n` quota units for `day` against `limit`.

    Returns True and persists the increment if `quota_used(day) + n <= limit`; otherwise
    returns False and leaves the counter untouched — quota exhaustion is a graceful no-op here,
    never an exception (callers enqueue the unspent query and move on, per ADR-0004 §3).
    """
    used = quota_used(conn, day)
    if used + n > limit:
        return False
    conn.execute(
        "INSERT INTO quota_counter (day, used) VALUES (?, ?)"
        " ON CONFLICT(day) DO UPDATE SET used = used + excluded.used",
        (day, n),
    )
    conn.commit()
    return True


def render_used(conn: sqlite3.Connection, day: str) -> int:
    """Headless renders already spent for `day`, or 0 if that day has no counter row yet.

    Separate counter/table from `quota_used` (CSE search quota) — ADR-0005 renders and
    ADR-0004 CSE searches are different resources and are never summed together.
    """
    row = conn.execute("SELECT used FROM render_counter WHERE day = ?", (day,)).fetchone()
    return row[0] if row else 0


def spend_render(conn: sqlite3.Connection, day: str, limit: int, n: int = 1) -> bool:
    """Try to spend `n` headless-render units for `day` against `limit` (ADR-0005 §4).

    Returns True and persists the increment if `render_used(day) + n <= limit`; otherwise
    returns False and leaves the counter untouched — exhaustion is a graceful no-op here, never
    an exception (callers report the remaining leads UNVERIFIED and move on).
    """
    used = render_used(conn, day)
    if used + n > limit:
        return False
    conn.execute(
        "INSERT INTO render_counter (day, used) VALUES (?, ?)"
        " ON CONFLICT(day) DO UPDATE SET used = used + excluded.used",
        (day, n),
    )
    conn.commit()
    return True


def cache_get_domain(conn: sqlite3.Connection, company: str) -> str | None:
    """Return the cached domain for `company`, or None on a cache miss."""
    row = conn.execute(
        "SELECT domain FROM company_domains WHERE company = ?", (company,)
    ).fetchone()
    return row[0] if row else None


def cache_put_domain(conn: sqlite3.Connection, company: str, domain: str) -> None:
    """Cache `domain` for `company` (overwrites any prior entry for the same company)."""
    conn.execute(
        "INSERT INTO company_domains (company, domain, created_at) VALUES (?, ?, ?)"
        " ON CONFLICT(company) DO UPDATE SET domain = excluded.domain,"
        " created_at = excluded.created_at",
        (company, domain, datetime.now().isoformat(timespec="seconds")),
    )
    conn.commit()


def enqueue(conn: sqlite3.Connection, query: str) -> None:
    """Append `query` to the overflow queue (FIFO), e.g. when quota is exhausted for the day."""
    conn.execute(
        "INSERT INTO pending_searches (query, enqueued_at) VALUES (?, ?)",
        (query, datetime.now().isoformat(timespec="seconds")),
    )
    conn.commit()


def drain(conn: sqlite3.Connection) -> list[str]:
    """Return and remove every pending query, oldest first (one-shot drain of the whole queue)."""
    rows = conn.execute("SELECT id, query FROM pending_searches ORDER BY id").fetchall()
    if rows:
        conn.executemany("DELETE FROM pending_searches WHERE id = ?", [(r[0],) for r in rows])
        conn.commit()
    return [r[1] for r in rows]


def _split_url_allowing_schemeless(url: str) -> SplitResult:
    """`urlsplit`, retried as a scheme-relative reference (`//` prefix) if the first parse found
    no host. A scheme-less URL like `www.linkedin.com/jobs/view/123456` (no `https://`) is
    otherwise placed entirely into `.path` by `urlsplit`, with an empty `.netloc`/`.hostname` —
    plan risk R5's warned failure — which would silently defeat host recognition below.
    """
    parsed = urlsplit(url)
    if not parsed.hostname and "://" not in url and not url.startswith("//"):
        parsed = urlsplit("//" + url)
    return parsed


def normalize_linkedin_url(url: str) -> str:
    """Canonicalize a LinkedIn job URL to `linkedin.com/jobs/view/{id}` for dedup.

    Handles the three real-world forms (plan risk R5): `/jobs/view/{id}`,
    `/jobs/view/{slug}-{id}` (numeric id is the trailing dash-separated token), and
    `?currentJobId={id}` (used on collection/search pages), plus scheme-less URLs (no
    `https://`). Shared by `is_duplicate` and `record_result` so both sides of a dedup check use
    the same canonical form. Host recognition is exact-or-subdomain on the lowercased hostname
    (`hostname == "linkedin.com"` or `hostname.endswith(".linkedin.com")` — `.hostname` already
    lowercases and strips port/userinfo), never a case-sensitive substring match, so mixed-case
    hosts normalize correctly and look-alike hosts (`linkedin.com.evil.io`, `notlinkedin.com`)
    are correctly rejected instead of colliding with real LinkedIn job ids. A URL that isn't a
    recognizable LinkedIn job link (no linkedin.com host, or no job id found) is returned
    unchanged, so non-LinkedIn tracker URLs (greenhouse, comeet, ...) still compare verbatim
    instead of being silently mangled.
    """
    parsed = _split_url_allowing_schemeless(url)
    host = parsed.hostname or ""
    if host != _LINKEDIN_HOST and not host.endswith(_LINKEDIN_HOST_SUFFIX):
        return url

    job_id = None
    path_match = _LINKEDIN_JOB_ID.search(parsed.path)
    if path_match:
        digits_match = _TRAILING_DIGITS.search(path_match.group(1))
        if digits_match:
            job_id = digits_match.group(1)

    if job_id is None:
        query = parse_qs(parsed.query)
        candidates = query.get("currentJobId") or []
        if candidates and candidates[0].isdigit():
            job_id = candidates[0]

    if job_id is None:
        return url
    return f"linkedin.com/jobs/view/{job_id}"


def record_result(
    conn: sqlite3.Connection,
    lead: Mapping[str, str],
    query_used: str,
    parse_status: str,
    resolved_domain: str | None = None,
) -> None:
    """Persist one search result row.

    `lead` needs `title`, `company`, `source_url` keys (the Slice-2 `Lead` shape — accepted
    here as a plain Mapping so this module has no dependency on base.py). A non-empty
    `source_url` is run through `normalize_linkedin_url` before insert so the UNIQUE constraint
    dedups on the canonical form; a URL that already exists (by that canonical form) is silently
    skipped rather than raising. An empty/missing `source_url` (a CSE item with no `link`) is
    stored as SQL `NULL`, not `""` — SQLite's UNIQUE constraint treats every `NULL` as distinct,
    so multiple linkless leads in the same run are each still recorded instead of the second
    onward silently colliding with (and being dropped as a duplicate of) the first empty-string
    row. `parse_status` must be 'ok' or 'needs_review' — checked explicitly here (raises
    ValueError) rather than left to the table's CHECK constraint, because `INSERT OR IGNORE`
    would otherwise swallow a CHECK failure the same way it swallows a UNIQUE-conflict dedup,
    hiding a real bug behind the graceful-dedup path.
    """
    if parse_status not in ("ok", "needs_review"):
        raise ValueError(f"parse_status must be 'ok' or 'needs_review', got {parse_status!r}")
    raw_source_url = lead.get("source_url") or ""
    conn.execute(
        "INSERT OR IGNORE INTO linkedin_dork_results"
        " (title, company, source_url, resolved_domain, query_used, created_at, parse_status)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            lead.get("title", ""),
            lead.get("company", ""),
            normalize_linkedin_url(raw_source_url) if raw_source_url else None,
            resolved_domain,
            query_used,
            datetime.now().isoformat(timespec="seconds"),
            parse_status,
        ),
    )
    conn.commit()


def is_duplicate(conn: sqlite3.Connection, source_url: str, jobs_json_path: Path | str) -> bool:
    """True if `source_url` (after LinkedIn normalization) already exists either as a `url` in
    the `jobs_json_path` tracker or as a `source_url` in `linkedin_dork_results`.

    Read-only against the tracker file — dedup check only, never writes `data/jobs.json`.
    """
    normalized = normalize_linkedin_url(source_url)

    jobs_json_path = Path(jobs_json_path)
    if jobs_json_path.exists():
        text = jobs_json_path.read_text(encoding="utf-8").strip()
        if text:
            for job in json.loads(text):
                url = job.get("url", "")
                if url and normalize_linkedin_url(url) == normalized:
                    return True

    row = conn.execute(
        "SELECT 1 FROM linkedin_dork_results WHERE source_url = ? LIMIT 1", (normalized,)
    ).fetchone()
    return row is not None
