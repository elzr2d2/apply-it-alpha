"""Comeet job-board URL parser. No network — parses the URL string only.

Matches: comeet.com/jobs/{company-slug}/{uid}/{role-slug}/{pos-uid}

`company` is the URL slug verbatim. `title` is the role-slug with hyphens replaced by spaces —
purely mechanical de-slugging (acceptable per the Truthfulness Law: no fact is added, only
reformatted), never re-cased or otherwise invented, so it stays lowercase exactly as it appears
in the URL.
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit

from sources.base import Lead

_PATH = re.compile(
    r"^/jobs/(?P<company>[^/]+)/(?P<uid>[^/]+)/(?P<role>[^/]+)/(?P<pos_uid>[^/]+)/?$"
)


def parse_url(url: str) -> Lead | None:
    """Parse a Comeet job URL into a `Lead`, or `None` if `url` doesn't match the known
    `/jobs/{company-slug}/{uid}/{role-slug}/{pos-uid}` path shape (or isn't a comeet.com host).

    Host recognition is exact-or-subdomain on the lowercased hostname (`hostname == "comeet.com"`
    or `hostname.endswith(".comeet.com")`), never a case-sensitive substring match, so look-alike
    hosts (`fakecomeet.com`, `comeet.com.evil.io`) are correctly rejected instead of being
    parsed as if they were genuine Comeet postings with false company/title provenance.
    """
    parsed = urlsplit(url)
    host = parsed.hostname or ""
    if host != "comeet.com" and not host.endswith(".comeet.com"):
        return None
    match = _PATH.match(parsed.path)
    if not match:
        return None
    title = match.group("role").replace("-", " ")
    return Lead(title=title, company=match.group("company"), source_url=url)
