"""Minimal GET-only JSON HTTP client. stdlib `urllib.request` only — no new dependency
(`.planning/LINKEDIN-DORK-PLAN.md` grounded facts: deps are locked, use stdlib urllib).

This is the single mock seam for every network call the `sources` package makes: every test
injects a fake callable in place of `get_json` instead of hitting the network (plan Slice 4).
"""
from __future__ import annotations

import json
from typing import Mapping
from urllib.parse import urlencode
from urllib.request import urlopen


DEFAULT_TIMEOUT = 30.0  # seconds — bounds a single call so a stalled connection cannot hang a
# discovery run forever (a quota unit is spent, via `store.spend_quota`, before this call runs).


def get_json(url: str, params: Mapping[str, str], timeout: float = DEFAULT_TIMEOUT) -> dict:
    """GET `url` with `params` url-encoded onto the query string and parse the JSON response.

    GET-only (ADR-0004 SS1 restricts the allowlisted provider call to the official CSE JSON
    endpoint) — no other HTTP verb is exposed. `timeout` (seconds, default `DEFAULT_TIMEOUT`)
    bounds this single call so a stalled/black-holed connection raises `URLError`/`TimeoutError`
    instead of blocking indefinitely (urllib's own default is to never time out). Callers still
    own retries; this function does not retry, so a timeout or transient error surfaces to the
    caller rather than being silently retried (ADR-0004 SS3: never a retry storm).
    """
    full_url = f"{url}?{urlencode(params)}"
    with urlopen(full_url, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))
