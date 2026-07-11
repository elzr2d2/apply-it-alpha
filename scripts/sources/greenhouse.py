"""Greenhouse job-board URL parser. No network — parses the URL string only.

Matches both known Greenhouse board hostnames:
  - boards.greenhouse.io/{company-slug}/jobs/{id}
  - job-boards.greenhouse.io/{company-slug}/jobs/{id}   (e.g.
    https://job-boards.greenhouse.io/acme-co/jobs/8486825002)

A Greenhouse job URL never carries the job title — only the ATS-internal numeric id and the
company slug. Fabricating a title from either would violate the Truthfulness Law, so `title` is
always left as `""` here (plan risk R4); a caller with the fetched page body could fill it in
later, but that is out of scope for this pure URL parser.
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit

from sources.base import Lead

_HOSTS = {"boards.greenhouse.io", "job-boards.greenhouse.io"}
_PATH = re.compile(r"^/(?P<company>[^/]+)/jobs/(?P<job_id>\d+)/?$")


def parse_url(url: str) -> Lead | None:
    """Parse a Greenhouse job URL into a `Lead`, or `None` if `url` doesn't match either known
    host + path shape. `company` is the URL slug verbatim (a slug is not a verified display
    name — plan risk R4); `title` is always `""` (see module docstring).
    """
    parsed = urlsplit(url)
    if parsed.netloc not in _HOSTS:
        return None
    match = _PATH.match(parsed.path)
    if not match:
        return None
    return Lead(title="", company=match.group("company"), source_url=url)
