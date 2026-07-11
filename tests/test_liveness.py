"""Tests for scripts/sources/liveness.py — ADR-0005 headless liveness verification.

No real browser, no network: the `render` seam is always injected (a plain callable or one that
raises `PlaywrightUnavailable`), so this suite must pass green whether or not the `playwright`
package (the `render` extra) is installed. All db state lives under `tmp_path` via
`store.connect`/`store.migrate`.
"""
from __future__ import annotations

import pytest

from sources import liveness, store
from sources.liveness import PlaywrightUnavailable, RenderedPage

ALLOWLIST = frozenset({"comeet.com", "boards.greenhouse.io", "job-boards.greenhouse.io"})
DAY = "2026-07-05"


def _migrated(tmp_path):
    conn = store.connect(tmp_path / "sources.db")
    store.migrate(conn)
    return conn


def _no_render_call(*_args, **_kwargs):  # pragma: no cover - fails a test if invoked
    raise AssertionError("render seam must not be called past a rejecting gate")


@pytest.fixture(autouse=True)
def _reset_render_clock(monkeypatch):
    monkeypatch.setattr(liveness, "_last_render_at", None)


# --- comeet heuristics -----------------------------------------------------------------------

def test_comeet_template_shell_is_dead(tmp_path):
    conn = _migrated(tmp_path)
    page = RenderedPage(title="{{position.name}}", text="Loading... {{position.name}}", status=200)
    result = liveness.verify_lead(
        "https://comeet.com/jobs/acme/00X/ai-engineer/00Y",
        conn=conn, allowlist=ALLOWLIST, cap=30, day=DAY,
        sleep=lambda _s: None, render=lambda _url: page,
    )
    assert result.verdict == "DEAD"


def test_comeet_real_posting_is_live(tmp_path):
    conn = _migrated(tmp_path)
    page = RenderedPage(
        title="AI Engineer at Acme",
        text="We are hiring an AI Engineer. Apply now.",
        status=200,
    )
    result = liveness.verify_lead(
        "https://comeet.com/jobs/acme/00X/ai-engineer/00Y",
        conn=conn, allowlist=ALLOWLIST, cap=30, day=DAY,
        sleep=lambda _s: None, render=lambda _url: page,
    )
    assert result.verdict == "LIVE"


def test_comeet_ambiguous_is_unverifiable(tmp_path):
    conn = _migrated(tmp_path)
    page = RenderedPage(title="", text="Some content with no template markers.", status=200)
    result = liveness.verify_lead(
        "https://comeet.com/jobs/acme/00X/ai-engineer/00Y",
        conn=conn, allowlist=ALLOWLIST, cap=30, day=DAY,
        sleep=lambda _s: None, render=lambda _url: page,
    )
    assert result.verdict == "UNVERIFIABLE"


# --- greenhouse heuristics ---------------------------------------------------------------------

def test_greenhouse_404_is_dead(tmp_path):
    conn = _migrated(tmp_path)
    page = RenderedPage(title="Page Not Found", text="Nothing here.", status=404)
    result = liveness.verify_lead(
        "https://boards.greenhouse.io/acme/jobs/12345",
        conn=conn, allowlist=ALLOWLIST, cap=30, day=DAY,
        sleep=lambda _s: None, render=lambda _url: page,
    )
    assert result.verdict == "DEAD"


def test_greenhouse_closed_marker_is_dead(tmp_path):
    conn = _migrated(tmp_path)
    page = RenderedPage(
        title="Acme Careers",
        text="This job is no longer available.",
        status=200,
    )
    result = liveness.verify_lead(
        "https://boards.greenhouse.io/acme/jobs/12345",
        conn=conn, allowlist=ALLOWLIST, cap=30, day=DAY,
        sleep=lambda _s: None, render=lambda _url: page,
    )
    assert result.verdict == "DEAD"


def test_greenhouse_real_posting_is_live(tmp_path):
    conn = _migrated(tmp_path)
    page = RenderedPage(
        title="AI Engineer - Acme",
        text="Role description...\nApply for this job",
        status=200,
    )
    result = liveness.verify_lead(
        "https://boards.greenhouse.io/acme/jobs/12345",
        conn=conn, allowlist=ALLOWLIST, cap=30, day=DAY,
        sleep=lambda _s: None, render=lambda _url: page,
    )
    assert result.verdict == "LIVE"


def test_greenhouse_ambiguous_is_unverifiable(tmp_path):
    conn = _migrated(tmp_path)
    page = RenderedPage(title="Acme Careers", text="Some unrelated body text.", status=200)
    result = liveness.verify_lead(
        "https://boards.greenhouse.io/acme/jobs/12345",
        conn=conn, allowlist=ALLOWLIST, cap=30, day=DAY,
        sleep=lambda _s: None, render=lambda _url: page,
    )
    assert result.verdict == "UNVERIFIABLE"


# --- denylist / allowlist gates --------------------------------------------------------------

@pytest.mark.parametrize("url", [
    "https://www.linkedin.com/jobs/view/123456",
    "https://jobs.linkedin.com/jobs/view/123456",
    "https://google.com/search?q=ai+engineer",
])
def test_denylisted_hosts_are_unverifiable_without_render_or_spend(tmp_path, url):
    conn = _migrated(tmp_path)
    result = liveness.verify_lead(
        url, conn=conn, allowlist=ALLOWLIST, cap=30, day=DAY,
        sleep=lambda _s: None, render=_no_render_call,
    )
    assert result.verdict == "UNVERIFIABLE"
    assert store.render_used(conn, DAY) == 0


def test_non_allowlisted_host_is_unverifiable_without_render_or_spend(tmp_path):
    conn = _migrated(tmp_path)
    result = liveness.verify_lead(
        "https://example.com/jobs/1",
        conn=conn, allowlist=ALLOWLIST, cap=30, day=DAY,
        sleep=lambda _s: None, render=_no_render_call,
    )
    assert result.verdict == "UNVERIFIABLE"
    assert store.render_used(conn, DAY) == 0


# --- cap exhaustion ----------------------------------------------------------------------------

def test_cap_exhausted_is_unverified_without_render(tmp_path):
    conn = _migrated(tmp_path)
    assert store.spend_render(conn, DAY, limit=1, n=1) is True  # pre-spend to cap

    result = liveness.verify_lead(
        "https://comeet.com/jobs/acme/00X/ai-engineer/00Y",
        conn=conn, allowlist=ALLOWLIST, cap=1, day=DAY,
        sleep=lambda _s: None, render=_no_render_call,
    )
    assert result.verdict == "UNVERIFIED"


def test_ordering_denylist_beats_allowlist_beats_cap(tmp_path):
    # LinkedIn is both denylisted and (deliberately) not in ALLOWLIST; cap=0 would also reject —
    # the denylist gate must win, producing UNVERIFIABLE rather than UNVERIFIED.
    conn = _migrated(tmp_path)
    result = liveness.verify_lead(
        "https://www.linkedin.com/jobs/view/123456",
        conn=conn, allowlist=ALLOWLIST, cap=0, day=DAY,
        sleep=lambda _s: None, render=_no_render_call,
    )
    assert result.verdict == "UNVERIFIABLE"
    assert store.render_used(conn, DAY) == 0


# --- playwright unavailable --------------------------------------------------------------------

def test_playwright_unavailable_is_unverifiable_with_install_message(tmp_path):
    conn = _migrated(tmp_path)

    def _raise_unavailable(_url):
        raise PlaywrightUnavailable(
            'Playwright is not installed. Install it with `py -m pip install -e ".[render]"` '
            "then `py -m playwright install chromium`."
        )

    result = liveness.verify_lead(
        "https://comeet.com/jobs/acme/00X/ai-engineer/00Y",
        conn=conn, allowlist=ALLOWLIST, cap=30, day=DAY,
        sleep=lambda _s: None, render=_raise_unavailable,
    )
    assert result.verdict == "UNVERIFIABLE"
    assert "pip install" in result.reason
    assert "playwright install chromium" in result.reason


def test_default_render_param_falls_back_to_the_real_render_seam(tmp_path, monkeypatch):
    """No `render=` override: exercises the wiring that falls back to the module's
    `_render_page` seam, without ever invoking a real browser or network call (that seam itself
    is monkeypatched here to raise, simulating an environment without `playwright` installed —
    the same path a genuinely uninstalled `playwright` package takes)."""
    conn = _migrated(tmp_path)

    def _raise_unavailable(_url):
        raise PlaywrightUnavailable(
            'Playwright is not installed. Install it with `py -m pip install -e ".[render]"` '
            "then `py -m playwright install chromium`."
        )

    monkeypatch.setattr(liveness, "_render_page", _raise_unavailable)

    result = liveness.verify_lead(
        "https://comeet.com/jobs/acme/00X/ai-engineer/00Y",
        conn=conn, allowlist=ALLOWLIST, cap=30, day=DAY,
        sleep=lambda _s: None,
    )
    assert result.verdict == "UNVERIFIABLE"
    assert "pip install" in result.reason


# --- courtesy delay ----------------------------------------------------------------------------

def test_courtesy_delay_sleeps_remaining_time_on_second_call(tmp_path, monkeypatch):
    conn = _migrated(tmp_path)
    fake_now = [1000.0]

    def fake_monotonic():
        return fake_now[0]

    sleeps: list[float] = []

    def fake_sleep(seconds):
        sleeps.append(seconds)

    monkeypatch.setattr(liveness.time, "monotonic", fake_monotonic)
    page = RenderedPage(title="AI Engineer", text="Apply for this job", status=200)

    liveness.verify_lead(
        "https://boards.greenhouse.io/acme/jobs/12345",
        conn=conn, allowlist=ALLOWLIST, cap=30, day=DAY,
        sleep=fake_sleep, render=lambda _url: page,
    )
    assert sleeps == []  # first call: nothing to wait for

    fake_now[0] += 0.5  # only 0.5s elapsed since the first render
    liveness.verify_lead(
        "https://boards.greenhouse.io/acme/jobs/67890",
        conn=conn, allowlist=ALLOWLIST, cap=30, day=DAY,
        sleep=fake_sleep, render=lambda _url: page,
    )
    assert len(sleeps) == 1
    assert sleeps[0] >= liveness.RENDER_DELAY_SECONDS - 0.5 - 1e-9
