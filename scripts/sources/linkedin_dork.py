"""LinkedIn dork search adapter over the Google Custom Search (CSE) JSON API.

Wires Slices 1-3: builds a `site:linkedin.com/jobs/view` dork query, spends quota
(`store.spend_quota`) before every CSE call, parses each result's title
(`parse.parse_linkedin_title`), normalizes its link for dedup (`store.normalize_linkedin_url`),
skips anything already tracked (`store.is_duplicate`), and persists the rest
(`store.record_result`) — including `needs_review` rows, which are recorded, never dropped.

Never fetches `linkedin.com` (or any job-site page) directly — only Google's CSE JSON envelope,
read through the injected `http` callable, is ever consumed (ADR-0004 SS2). Dependency injection
throughout (`conn`, `http`, `jobs_json_path`, `quota`) — no module-level `ROOT`, no global
connection (plan risks R6/R7), so tests fully control where state lives.
"""
from __future__ import annotations

from typing import Callable, Iterable, Mapping
from urllib.parse import urlsplit

from sources import parse, store

CSE_ENDPOINT = "https://www.googleapis.com/customsearch/v1"

# Job-board hosts (or their subdomains) never count as a company's own careers domain (plan
# Slice 4 domain-resolution filter).
_BANNED_DOMAIN_HOSTS = ("linkedin.com", "indeed.com", "glassdoor.com")

HttpGet = Callable[[str, Mapping[str, str]], dict]


def _keyword_text(keywords: str | Iterable[str]) -> str:
    """Normalize `keywords` (one role keyword or several) into a single space-joined string."""
    if isinstance(keywords, str):
        return keywords
    return " ".join(keywords)


def _build_search_query(keywords: str | Iterable[str], location: str | None) -> str:
    """Build the CSE query text: role keyword(s) + optional location + the
    `site:linkedin.com/jobs/view` dork scoping the search to LinkedIn job-view pages.
    """
    parts = [_keyword_text(keywords)]
    if location:
        parts.append(location)
    parts.append("site:linkedin.com/jobs/view")
    return " ".join(part for part in parts if part)


def _domain_query(company: str) -> str:
    """Build the second, domain-resolution CSE query for `company` (plan Slice 4 literal).

    `company` comes from parsing a Google-indexed LinkedIn job title, which is attacker-authorable
    text, not a trusted literal — double quotes are stripped before interpolation so an embedded
    `"` can't close the quoted phrase early and inject a live search operator (e.g. a crafted
    title yielding company `Acme" site:attacker.io "`) into this query.
    """
    safe_company = company.replace('"', "")
    return f'"{safe_company}" careers site'


def _is_banned_host(host: str) -> bool:
    """True if `host` is (or is a subdomain of) linkedin.com/indeed.com/glassdoor.com."""
    host = host.lower()
    return any(host == banned or host.endswith("." + banned) for banned in _BANNED_DOMAIN_HOSTS)


def _resolve_domain(
    company: str,
    *,
    conn,
    http: HttpGet,
    key: str,
    cx: str,
    quota: int,
    day: str,
) -> str | None:
    """Resolve `company`'s own domain: cache first; on a cache miss, spend one more
    quota-checked CSE query and take the first result host that isn't a banned job-board host.

    Returns `None` (caching nothing) when no usable result is found, or when quota is exhausted
    for `day` — plan risk R3: leave `resolved_domain` NULL and continue, never error/retry.
    """
    cached = store.cache_get_domain(conn, company)
    if cached is not None:
        return cached

    if not store.spend_quota(conn, day, quota, n=1):
        return None

    response = http(CSE_ENDPOINT, {"key": key, "cx": cx, "q": _domain_query(company)})
    for item in response.get("items", []):
        # `.hostname` (not `.netloc`) so an explicit port or userinfo on a banned job-board link
        # (e.g. "www.linkedin.com:443", or a userinfo-prefixed variant) can't slip past `_is_banned_host`.
        host = urlsplit(item.get("link", "")).hostname or ""
        if host and not _is_banned_host(host):
            store.cache_put_domain(conn, company, host)
            return host
    return None


def search(
    keywords: str | Iterable[str],
    location: str | None,
    *,
    conn,
    http: HttpGet,
    key: str,
    cx: str,
    quota: int,
    jobs_json_path,
) -> list[dict]:
    """Run one LinkedIn dork search over Google CSE and return the newly recorded rows.

    Pending-first: queries left in `pending_searches` by an earlier quota-exhausted run are
    drained (`store.drain`, FIFO) and executed *before* today's new query, each through the same
    result-processing path — this is where the overflow queue actually gets replayed. Every
    query (pending or new) is quota-checked (`store.spend_quota`) before its CSE call; the
    moment quota is exhausted, every not-yet-executed query — the drained remainder and possibly
    the new query itself — is re-enqueued in its original FIFO order and the rows processed so
    far are returned with no error (ADR-0004 SS3). No query is ever lost: anything drained but
    not executed goes straight back into `pending_searches`.

    For each CSE item of an executed query: parses the title, normalizes the link, skips
    duplicates (`store.is_duplicate` against `jobs_json_path` and prior results), resolves the
    company's domain (cache first, else one more quota-checked query — plan risk R3), and
    persists the row via `store.record_result`. `needs_review` rows are recorded and returned
    like `"ok"` rows — never dropped.
    """
    day = store.local_iso_date()
    queries = store.drain(conn)  # FIFO: oldest queued query first ...
    queries.append(_build_search_query(keywords, location))  # ... today's new query last

    rows: list[dict] = []
    for index, query in enumerate(queries):
        if not store.spend_quota(conn, day, quota, n=1):
            for unexecuted in queries[index:]:
                store.enqueue(conn, unexecuted)
            return rows
        rows.extend(
            _execute_query(
                query,
                conn=conn,
                http=http,
                key=key,
                cx=cx,
                quota=quota,
                day=day,
                jobs_json_path=jobs_json_path,
            )
        )
    return rows


def _execute_query(
    query: str,
    *,
    conn,
    http: HttpGet,
    key: str,
    cx: str,
    quota: int,
    day: str,
    jobs_json_path,
) -> list[dict]:
    """Execute one already-quota-spent CSE query and record/return its result rows.

    The shared result-processing path for pending (drained) and new queries alike — parse,
    dedup, domain-resolve, persist (see `search`'s docstring for the per-item contract).
    """
    response = http(CSE_ENDPOINT, {"key": key, "cx": cx, "q": query})

    rows: list[dict] = []
    for item in response.get("items", []):
        title, company, parse_status = parse.parse_linkedin_title(item.get("title", ""))
        raw_link = item.get("link", "")

        if not raw_link:
            # No link at all: never dedup against "" (every subsequent linkless item would
            # collide with the same empty key and be silently dropped — "needs_review rows are
            # recorded, never dropped" must hold even with no URL) and never claim "ok" (a lead
            # with no URL isn't a confident parse regardless of how clean the title was).
            source_url = ""
            parse_status = "needs_review"
        else:
            source_url = store.normalize_linkedin_url(raw_link)
            if store.is_duplicate(conn, source_url, jobs_json_path):
                continue

        resolved_domain = None
        if company:
            resolved_domain = _resolve_domain(
                company, conn=conn, http=http, key=key, cx=cx, quota=quota, day=day
            )

        lead = {"title": title or "", "company": company or "", "source_url": source_url}
        store.record_result(
            conn, lead, query_used=query, parse_status=parse_status, resolved_domain=resolved_domain
        )
        rows.append({**lead, "parse_status": parse_status})

    return rows
