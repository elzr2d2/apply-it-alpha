"""Generate Google-dork search queries for job discovery.

apply-it never scrapes or automates job sites (hard rule #2 + LinkedIn ToS). This module only
*assembles query strings*; historically the human ran them in their own browser and pasted back
a JD. Per ADR-0004, query strings built for the LinkedIn dork case may now also be executed
programmatically through the allowlisted Google CSE path (`scripts/sources/linkedin_dork.py`) —
Google's own index only, never a direct fetch of linkedin.com or any job-site page. This module
itself still only assembles strings; it does not call that adapter or the network. The selected
positioning mode drives the keywords (see .planning/POSITIONING-SPEC.md).
"""
from __future__ import annotations

# Canonical modes must match POSITIONING-SPEC / tests/oracle. Keyword clauses are the discovery
# vocabulary per mode.
MODE_KEYWORDS: dict[str, list[str]] = {
    "AI SDLC / DevTools": ['"AI agents"', '"developer productivity"', "SDLC",
                            '"code review"', "DevTools", "CI/CD"],
    "AI Audio / Creator-Tech": ["audio", "speech", "TTS", "video", "creator", "media", "lyric"],
    "Automation / SDET": ["SDET", '"QA automation"', '"test automation"', "Playwright", "pytest"],
    "AI Platform / Internal Tools": ['"platform engineer"', '"internal tools"', '"ML platform"',
                                     '"developer enablement"', "observability"],
}

# ATS/board hosts Israeli tech commonly posts on.
HOSTS: list[str] = ["greenhouse.io", "lever.co", "comeet.com", "jobs.ashbyhq.com", "workable.com"]

# Geo clauses.
GEO: dict[str, list[str]] = {
    "Israel": ["Israel", '"Tel Aviv"', "ישראל", '"תל אביב"'],
    "North": ["Haifa", "Yokneam", "Karmiel", "Nazareth", '"צפון"'],
}


def _or(terms: list[str]) -> str:
    """Wrap OR-joined terms in parentheses."""
    return "(" + " OR ".join(terms) + ")"


def generate_dorks(mode: str, geo: str | None = "Israel",
                   companies: list[str] | None = None,
                   geo_terms: list[str] | None = None) -> list[str]:
    """Return ready-to-paste Google search queries for a positioning mode.

    Geo is fully optional so a later UI can feed arbitrary location terms via prompt without a code
    change. Precedence: explicit ``geo_terms`` (raw strings, e.g. a "Center"/Gush-Dan set) override
    the named ``geo`` preset; ``geo=None`` with no ``geo_terms`` omits the geo clause entirely.

    The human can run these queries in their own browser as before. Since ADR-0004, the
    `site:linkedin.com/jobs` query may instead be executed via the allowlisted Google CSE adapter
    (`scripts/sources/linkedin_dork.py`) — this function itself still only assembles the strings
    and calls nothing. Raises ValueError on an unknown mode or an unknown named geo preset (fail
    loud — don't silently return generic queries).
    """
    if mode not in MODE_KEYWORDS:
        raise ValueError(f"unknown mode {mode!r}; expected one of {sorted(MODE_KEYWORDS)}")

    if geo_terms:
        # Raw UI/CLI terms arrive unquoted; a multi-word term must be phrase-quoted or Google reads
        # it as AND'd tokens. Presets are already quoted, so this path only touches geo_terms.
        terms = [t if (" " not in t or t.startswith('"')) else f'"{t}"' for t in geo_terms]
    elif geo is None:
        terms = None
    elif geo in GEO:
        terms = GEO[geo]
    else:
        raise ValueError(f"unknown geo {geo!r}; expected one of {sorted(GEO)} (or pass geo_terms)")

    kw = _or(MODE_KEYWORDS[mode])
    host = _or([f"site:{h}" for h in HOSTS])
    geo_clause = f" {_or(terms)}" if terms else ""   # leading space only when a clause exists

    queries = [
        f"{host} {kw}{geo_clause}",              # boards
        f"site:linkedin.com/jobs {kw}{geo_clause}",  # public LinkedIn postings via Google (not scraping)
    ]
    if companies:
        queries.append(f"{host} {_or(companies)}")   # company-targeted (seed from TechMap)
    return queries


def _main(argv: list[str] | None = None) -> int:
    """Thin CLI: print ready-to-paste dorks. apply-it never runs them — the human does."""
    import argparse
    import sys

    # Queries contain non-Latin geo terms (Hebrew); Windows' default cp1252 stdout can't encode them.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        description="Print Google-dork job-search queries for a positioning mode. "
                    "You run them in your own browser and paste back a JD — apply-it never scrapes.")
    parser.add_argument("--mode", required=True, choices=sorted(MODE_KEYWORDS),
                        help="positioning mode driving the keywords")
    parser.add_argument("--geo", default="Israel", choices=[*sorted(GEO), "none"],
                        help="named geo preset, or 'none' to omit the geo clause (default: Israel)")
    parser.add_argument("--geo-term", action="append", dest="geo_terms", metavar="TERM",
                        help="raw location term; overrides --geo (repeatable, e.g. --geo-term 'Tel Aviv')")
    parser.add_argument("--company", action="append", dest="companies", metavar="NAME",
                        help="add a company-targeted query (repeatable)")
    args = parser.parse_args(argv)

    geo = None if args.geo == "none" else args.geo
    for query in generate_dorks(args.mode, geo, args.companies, args.geo_terms):
        print(query)
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
