"""Headless-render liveness verification for a single already-discovered lead (ADR-0005).

Scope is intentionally narrow: `verify_lead` decides whether one lead URL is a real, currently
open posting. It never discovers, searches, or drives a login/apply flow (that stays out of
scope per ADR-0005 §1/§2 and ADR-0004). No network happens at import time — Playwright is
imported lazily inside `_render_page` so this module (and every caller that only wants the
gating logic) stays importable and testable without the `render` extra installed.

Gating order in `verify_lead` is load-bearing and must not be reordered: denylist check, then
allowlist check, then the daily render-cap spend, then the courtesy delay, then the actual
render + per-host verdict heuristics. Each earlier gate that rejects a lead returns immediately
without touching any of the later machinery (no wasted render-cap spend on a denylisted or
non-allowlisted host, no render attempt once the cap is exhausted).

The daily render-cap unit is spent *before* the render happens (it counts render attempts, not
render successes) — including the case where Playwright itself is unavailable. That spend is
deliberately not refunded on a `PlaywrightUnavailable` failure: the attempt was still made in the
sense that this call would have rendered had Playwright been installed, and refunding would let a
misconfigured environment retry-storm the counter every call. Tests assert the resulting verdict,
not counter refunds.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from urllib.parse import urlsplit

from sources import config, store

RENDER_DELAY_SECONDS = 2.0

_COMEET_HOSTS = frozenset({"comeet.com"})
_GREENHOUSE_HOSTS = frozenset({"boards.greenhouse.io", "job-boards.greenhouse.io"})

_COMEET_DEAD_MARKERS = ("no open position",)
_GREENHOUSE_DEAD_MARKERS = (
    "the job you're looking for is no longer open",
    "this job is no longer available",
    "page not found",
    "404 not found",
)
_GREENHOUSE_LIVE_MARKERS = ("apply for this job", "submit application")

# Module-level "last render" clock (monotonic seconds). Deliberately mutable/global — a shared,
# process-wide courtesy-delay throttle across every call, not per-lead state. Tests reset it via
# `monkeypatch.setattr(liveness, "_last_render_at", None)` and fake `time.monotonic`.
_last_render_at: float | None = None


class PlaywrightUnavailable(Exception):
    """Raised when the `playwright` package (the `render` optional extra) is not installed."""


@dataclass
class RenderedPage:
    """Minimal read-only result of one headless render (ADR-0005 §2: no interaction)."""

    title: str
    text: str
    status: int | None


@dataclass
class LivenessResult:
    """Outcome of `verify_lead`.

    `verdict` is one of "LIVE", "DEAD", "UNVERIFIABLE", "UNVERIFIED". `UNVERIFIABLE" means the
    check could not honestly produce LIVE/DEAD (denylisted/non-allowlisted host, Playwright
    unavailable, or an ambiguous render) — never guessed. `UNVERIFIED` means the check was never
    attempted because the daily render budget is exhausted for the day (graceful degradation,
    ADR-0005 §4), distinct from an ambiguous render.
    """

    verdict: str
    reason: str
    url: str
    title: str = ""
    text: str = ""


def _host_matches(host: str, hosts) -> bool:
    """Exact-or-subdomain match, same style as `sources/comeet.py`'s host recognition — never a
    substring match, so look-alike hosts are not mistakenly matched."""
    return any(host == h or host.endswith("." + h) for h in hosts)


def _host_family(host: str) -> str | None:
    """Which per-host verdict heuristic applies to `host`, or None if none does."""
    if _host_matches(host, _COMEET_HOSTS):
        return "comeet"
    if _host_matches(host, _GREENHOUSE_HOSTS):
        return "greenhouse"
    return None


def _render_page(url: str) -> RenderedPage:
    """Render `url` headlessly (real Playwright implementation; the seam `verify_lead` calls by
    default). Zero interaction: navigate, wait for load, read title/body text/status, close the
    browser (ADR-0005 §2) — no clicks, form fills, scroll loops, auth, or cookie persistence.

    Raises `PlaywrightUnavailable` if the `playwright` package isn't installed (the `render`
    optional extra). Import is lazy/inside-function on purpose: importing this module must never
    require Playwright, and no network/browser activity happens at import time.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise PlaywrightUnavailable(
            "Playwright is not installed. Install it with "
            '`py -m pip install -e ".[render]"` then `py -m playwright install chromium`.'
        ) from exc

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            response = page.goto(url, timeout=30_000, wait_until="networkidle")
            title = page.title()
            text = page.inner_text("body")
            status = response.status if response is not None else None
        finally:
            browser.close()
    return RenderedPage(title=title, text=text, status=status)


def _apply_courtesy_delay(sleep) -> None:
    """Sleep the remainder of `RENDER_DELAY_SECONDS` since the last render, if any, then record
    this render's start time. `sleep` is injected (defaults to `time.sleep` at the `verify_lead`
    call site) so tests never actually block."""
    global _last_render_at
    now = time.monotonic()
    if _last_render_at is not None:
        elapsed = now - _last_render_at
        remaining = RENDER_DELAY_SECONDS - elapsed
        if remaining > 0:
            sleep(remaining)
    _last_render_at = time.monotonic()


def _comeet_verdict(page: RenderedPage, url: str) -> LivenessResult:
    """Comeet heuristic: an unrendered `{{...}}` Handlebars marker (the raw client-side template
    shell that is served identically for real *and* fabricated URLs — the failure this ADR
    exists to fix) or a "no open position" message means DEAD. A non-empty title with non-empty,
    marker-free body text is treated as a genuine rendered posting -> LIVE. Anything else
    (missing title, empty body, or otherwise inconclusive) is honestly UNVERIFIABLE — never
    guessed as LIVE.
    """
    text_lower = page.text.lower()
    if "{{" in page.text or any(marker in text_lower for marker in _COMEET_DEAD_MARKERS):
        return LivenessResult(
            "DEAD", "comeet template shell / no such position", url, page.title, page.text
        )
    if page.title.strip() and page.text.strip():
        return LivenessResult(
            "LIVE", "comeet: real posting rendered", url, page.title, page.text
        )
    return LivenessResult(
        "UNVERIFIABLE",
        "comeet: ambiguous render (no template markers, no confident real-posting signal)",
        url,
        page.title,
        page.text,
    )


def _greenhouse_verdict(page: RenderedPage, url: str) -> LivenessResult:
    """Greenhouse heuristic: HTTP 404 or a "no longer open/available"/page-not-found marker means
    DEAD. A non-empty title plus an apply-form marker ("Apply for this job" / "Submit
    application") means a real posting -> LIVE. Anything else is honestly UNVERIFIABLE.
    """
    text_lower = page.text.lower()
    if page.status == 404 or any(marker in text_lower for marker in _GREENHOUSE_DEAD_MARKERS):
        return LivenessResult(
            "DEAD", "greenhouse: posting closed or not found", url, page.title, page.text
        )
    if page.title.strip() and any(marker in text_lower for marker in _GREENHOUSE_LIVE_MARKERS):
        return LivenessResult(
            "LIVE", "greenhouse: real posting rendered (apply form present)", url, page.title, page.text
        )
    return LivenessResult(
        "UNVERIFIABLE",
        "greenhouse: ambiguous render (no closed marker, no apply-form marker)",
        url,
        page.title,
        page.text,
    )


def verify_lead(
    url: str,
    *,
    conn,
    allowlist,
    cap: int,
    day: str | None = None,
    sleep=time.sleep,
    render=None,
) -> LivenessResult:
    """Verify one lead URL is a real, currently open posting via headless render (ADR-0005).

    `conn` is a migrated `sources.store` sqlite connection; `allowlist` is an iterable of ATS
    hosts (e.g. `config.ats_render_allowlist()`); `cap` is the daily render limit
    (`config.render_daily_cap()`); `day` defaults to `store.local_iso_date()`. `sleep` and
    `render` are injection seams for tests (default `time.sleep` / the real `_render_page`) —
    production callers should not need to pass either.

    Gating order (see module docstring): denylist -> allowlist -> render-cap spend -> courtesy
    delay -> render + per-host heuristic. Each rejecting gate returns immediately without
    touching later machinery.
    """
    render_fn = render if render is not None else _render_page
    host = (urlsplit(url).hostname or "").lower()

    if _host_matches(host, config.RENDER_DENYLIST):
        return LivenessResult("UNVERIFIABLE", "host permanently excluded", url)

    if not _host_matches(host, allowlist):
        return LivenessResult("UNVERIFIABLE", "host not allowlisted", url)

    resolved_day = day if day is not None else store.local_iso_date()
    if not store.spend_render(conn, resolved_day, cap):
        return LivenessResult("UNVERIFIED", "daily render cap exhausted; retry tomorrow", url)

    _apply_courtesy_delay(sleep)

    try:
        page = render_fn(url)
    except PlaywrightUnavailable as exc:
        return LivenessResult("UNVERIFIABLE", str(exc), url)

    family = _host_family(host)
    if family == "comeet":
        return _comeet_verdict(page, url)
    if family == "greenhouse":
        return _greenhouse_verdict(page, url)
    return LivenessResult(
        "UNVERIFIABLE", "no verdict heuristic for host", url, page.title, page.text
    )
