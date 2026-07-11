"""Shared adapter contracts for discovery sources. No network, no AI calls.

`Lead` is the common shape every source adapter produces. URL-parser adapters (greenhouse,
comeet — this slice) implement `parse_url`; the search adapter (`linkedin_dork`, Slice 4)
implements `search`. Kept in one small file per the plan's "keep surface small" interfaces
section (.planning/LINKEDIN-DORK-PLAN.md).

Adapters satisfy these contracts structurally (duck typing) — a plain module with a matching
`parse_url`/`search` attribute is a valid adapter; no base class to inherit from.
"""
from __future__ import annotations

from typing import Protocol, TypedDict, runtime_checkable


class Lead(TypedDict):
    """One discovered job lead. Every field is a fact read off a URL or search result — never
    invented (Truthfulness Law). A field that cannot be determined from the source is left as
    `""`, not guessed (see plan risk R4, e.g. Greenhouse URLs never carry a title).
    """

    title: str
    company: str
    source_url: str


@runtime_checkable
class UrlParserAdapter(Protocol):
    """Contract for sources that turn a known job-board URL shape into a `Lead` purely by
    parsing the URL string — no network, no fetch. Implemented by `greenhouse.py`/`comeet.py`.
    """

    def parse_url(self, url: str) -> Lead | None:
        """Return a `Lead` for `url` if it matches this adapter's URL shape, else `None`."""
        ...


@runtime_checkable
class SearchAdapter(Protocol):
    """Contract for sources that execute a search query against an external index (e.g.
    `linkedin_dork` over Google CSE, Slice 4). Not implemented by greenhouse/comeet.
    """

    def search(self, keywords, location, *, conn, http, key, cx, quota, jobs_json_path) -> list[dict]:
        """Run one search and return result rows (`Lead` fields + `parse_status` per row)."""
        ...
