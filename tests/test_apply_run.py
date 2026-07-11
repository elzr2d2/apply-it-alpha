"""Tests for `run_apply` (ADR-0007 slice S4) â€” the injectable-browser form-filling engine.

No test in this module may launch a real browser or touch the network: every test injects a
`FakeBrowser`/`FakePage`, and `test_real_browser_never_launched` proves the real `_build_browser`
is never invoked on the happy path via a sentinel.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from apply import driver


class FakePage:
    """Records every call `run_apply` makes so tests can assert exact call shape."""

    def __init__(self, required_field_keys: list[str] | None = None):
        self._required_field_keys = required_field_keys or []
        self.goto_calls: list[str] = []
        self.fill_calls: dict[str, str] = {}
        self.upload_calls: dict[str, Path] = {}
        self.screenshot_calls: list[Path] = []
        self.click_calls: list[str] = []

    def goto(self, url: str) -> None:
        self.goto_calls.append(url)

    def required_field_keys(self) -> list[str]:
        return self._required_field_keys

    def fill(self, key: str, value: str) -> None:
        self.fill_calls[key] = value

    def set_input_files(self, role: str, path: Path) -> None:
        self.upload_calls[role] = path

    def screenshot(self, path: Path) -> None:
        path.write_bytes(b"fake-png")
        self.screenshot_calls.append(path)

    def click(self, selector: str) -> None:
        self.click_calls.append(selector)


class FakeBrowser:
    def __init__(self, page: FakePage):
        self._page = page

    def new_page(self) -> FakePage:
        return self._page


def _plan(tmp_path):
    job_dir = tmp_path / "jobs" / "2026-01-01__acme__ai-engineer"
    job_dir.mkdir(parents=True)
    resume = job_dir / "resume.pdf"
    resume.write_text("resume bytes", encoding="utf-8")
    return driver.AnswersPlan(
        fields={"email": "a@example.com", "why_us": "Because X"},
        uploads={"resume": resume},
    )


GH_URL = "https://boards.greenhouse.io/acme/jobs/123"


def test_fill_uses_only_mapped_values(tmp_path):
    plan = _plan(tmp_path)
    page = FakePage(required_field_keys=["email", "why_us"])
    browser = FakeBrowser(page)

    driver.run_apply(GH_URL, plan, screenshot_dir=tmp_path, browser=browser)

    assert page.fill_calls == plan.fields


def test_uploads_attached(tmp_path):
    plan = _plan(tmp_path)
    page = FakePage(required_field_keys=[])
    browser = FakeBrowser(page)

    driver.run_apply(GH_URL, plan, screenshot_dir=tmp_path, browser=browser)

    assert page.upload_calls == plan.uploads


def test_screenshot_written(tmp_path):
    plan = _plan(tmp_path)
    page = FakePage(required_field_keys=[])
    browser = FakeBrowser(page)

    result = driver.run_apply(GH_URL, plan, screenshot_dir=tmp_path, browser=browser)

    assert len(page.screenshot_calls) == 1
    assert page.screenshot_calls[0].parent == tmp_path
    assert result.screenshot == page.screenshot_calls[0]
    assert result.screenshot.exists()


def test_no_submit_flag_stops_at_review(tmp_path):
    plan = _plan(tmp_path)
    page = FakePage(required_field_keys=[])
    browser = FakeBrowser(page)

    result = driver.run_apply(GH_URL, plan, submit=False, screenshot_dir=tmp_path, browser=browser)

    assert page.click_calls == []
    assert result.submitted is False
    assert "review-gate" in result.stopped_reason


def test_unmapped_required_stops_before_fill(tmp_path):
    plan = _plan(tmp_path)
    page = FakePage(required_field_keys=["email", "why_us", "phone"])
    browser = FakeBrowser(page)

    result = driver.run_apply(GH_URL, plan, screenshot_dir=tmp_path, browser=browser)

    assert page.fill_calls == {}
    assert page.screenshot_calls == []
    assert page.click_calls == []
    assert result.unmapped == ["phone"]
    assert result.filled is False
    assert result.screenshot is None


def test_host_guard_before_browser(tmp_path):
    plan = _plan(tmp_path)
    page = FakePage(required_field_keys=[])
    browser = FakeBrowser(page)

    with pytest.raises(driver.HostError):
        driver.run_apply(
            "https://jobs.lever.co/acme/123", plan, screenshot_dir=tmp_path, browser=browser
        )

    assert page.goto_calls == []


def test_real_browser_never_launched(tmp_path, monkeypatch):
    def _sentinel():
        raise AssertionError("real browser must never launch in tests")

    monkeypatch.setattr(driver, "_build_browser", _sentinel)

    plan = _plan(tmp_path)
    page = FakePage(required_field_keys=[])
    browser = FakeBrowser(page)

    driver.run_apply(GH_URL, plan, screenshot_dir=tmp_path, browser=browser)
    # No assertion error raised => sentinel never triggered.


def test_submit_true_requires_job_dir_and_now(tmp_path):
    """S5 wires the submit path; the S4-era guard that submit=True needs its gating context
    (job_dir, now) still refuses before any click, now via a ValueError. Full submit-path
    coverage (approval re-check, double-apply guard, the happy path) lives in
    tests/test_apply_submit.py."""
    plan = _plan(tmp_path)
    page = FakePage(required_field_keys=[])
    browser = FakeBrowser(page)

    with pytest.raises(ValueError):
        driver.run_apply(GH_URL, plan, submit=True, screenshot_dir=tmp_path, browser=browser)

    assert page.click_calls == []


def test_playwright_unavailable_surfaced(monkeypatch):
    import builtins

    real_import = builtins.__import__

    def _fake_import(name, *args, **kwargs):
        if name == "playwright.sync_api":
            raise ImportError("no playwright")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _fake_import)

    with pytest.raises(driver.PlaywrightUnavailable):
        driver._build_browser()
