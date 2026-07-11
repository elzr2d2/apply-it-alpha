"""Tests for the `submit=True` path in `run_apply` (ADR-0007 slice S5) â€” the ONLY irreversible
action in the codebase (the final Submit click).

No test in this module may launch a real browser or touch the network: every test injects a
`FakeBrowser`/`FakePage`, and `test_real_browser_never_launched` proves the real `_build_browser`
is never invoked on the submit happy path via a sentinel. Every gate is proven to independently
block the click before a browser is even built.
"""
from __future__ import annotations

import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from apply import driver

_spec = importlib.util.spec_from_file_location(
    "no_autosubmit", Path(__file__).resolve().parent.parent / ".claude" / "hooks" / "no_autosubmit.py"
)
no_autosubmit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(no_autosubmit)

GH_URL = "https://boards.greenhouse.io/acme/jobs/123"
NOW = datetime(2026, 7, 11, 12, 0, 0, tzinfo=timezone.utc)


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


def _job_dir(tmp_path) -> Path:
    job_dir = tmp_path / "jobs" / "2026-01-01__acme__ai-engineer"
    job_dir.mkdir(parents=True)
    return job_dir


def _plan(job_dir: Path) -> driver.AnswersPlan:
    resume = job_dir / "resume.pdf"
    resume.write_text("resume bytes", encoding="utf-8")
    return driver.AnswersPlan(
        fields={"email": "a@example.com", "why_us": "Because X"},
        uploads={"resume": resume},
    )


def _write_marker(job_dir: Path, *, expires_at=None, url=GH_URL, include_expires=True):
    doc = {
        "job_id": job_dir.name,
        "url": url,
        "approved_at": (NOW - timedelta(hours=1)).isoformat(),
        "approved_by": "human",
        "note": "",
    }
    if include_expires:
        doc["expires_at"] = expires_at.isoformat()
    (job_dir / driver.APPROVAL_FILENAME).write_text(json.dumps(doc), encoding="utf-8")


def test_submit_without_marker_no_click(tmp_path):
    job_dir = _job_dir(tmp_path)
    plan = _plan(job_dir)
    page = FakePage(required_field_keys=[])
    browser = FakeBrowser(page)

    result = driver.run_apply(
        GH_URL, plan, submit=True, screenshot_dir=tmp_path, browser=browser, job_dir=job_dir, now=NOW
    )

    assert page.click_calls == []
    assert result.submitted is False
    assert result.stopped_reason == "no approval marker"


def test_submit_expired_marker_no_click(tmp_path):
    job_dir = _job_dir(tmp_path)
    plan = _plan(job_dir)
    _write_marker(job_dir, expires_at=NOW - timedelta(seconds=1))
    page = FakePage(required_field_keys=[])
    browser = FakeBrowser(page)

    result = driver.run_apply(
        GH_URL, plan, submit=True, screenshot_dir=tmp_path, browser=browser, job_dir=job_dir, now=NOW
    )

    assert page.click_calls == []
    assert result.submitted is False
    assert "expired" in result.stopped_reason


def test_submit_missing_expires_at_no_click(tmp_path):
    job_dir = _job_dir(tmp_path)
    plan = _plan(job_dir)
    _write_marker(job_dir, include_expires=False)
    page = FakePage(required_field_keys=[])
    browser = FakeBrowser(page)

    result = driver.run_apply(
        GH_URL, plan, submit=True, screenshot_dir=tmp_path, browser=browser, job_dir=job_dir, now=NOW
    )

    assert page.click_calls == []
    assert result.submitted is False
    assert "expires_at" in result.stopped_reason


def test_submit_url_mismatch_no_click(tmp_path):
    job_dir = _job_dir(tmp_path)
    plan = _plan(job_dir)
    _write_marker(job_dir, expires_at=NOW + timedelta(hours=1), url="https://boards.greenhouse.io/other/jobs/999")
    page = FakePage(required_field_keys=[])
    browser = FakeBrowser(page)

    result = driver.run_apply(
        GH_URL, plan, submit=True, screenshot_dir=tmp_path, browser=browser, job_dir=job_dir, now=NOW
    )

    assert page.click_calls == []
    assert result.submitted is False
    assert "url mismatch" in result.stopped_reason


def test_submit_already_submitted_no_click(tmp_path):
    job_dir = _job_dir(tmp_path)
    plan = _plan(job_dir)
    _write_marker(job_dir, expires_at=NOW + timedelta(hours=1))
    (job_dir / driver.SUBMITTED_FILENAME).write_text("{}", encoding="utf-8")
    page = FakePage(required_field_keys=[])
    browser = FakeBrowser(page)

    result = driver.run_apply(
        GH_URL, plan, submit=True, screenshot_dir=tmp_path, browser=browser, job_dir=job_dir, now=NOW,
        force=False,
    )

    assert page.click_calls == []
    assert result.submitted is False
    assert "already submitted" in result.stopped_reason
    # The fresh approval marker was never touched (no revoke, since we never reached the click).
    assert (job_dir / driver.APPROVAL_FILENAME).exists()


def test_submit_already_submitted_force_allows(tmp_path):
    job_dir = _job_dir(tmp_path)
    plan = _plan(job_dir)
    _write_marker(job_dir, expires_at=NOW + timedelta(hours=1))
    (job_dir / driver.SUBMITTED_FILENAME).write_text("{}", encoding="utf-8")
    page = FakePage(required_field_keys=["email", "why_us"])
    browser = FakeBrowser(page)

    result = driver.run_apply(
        GH_URL, plan, submit=True, screenshot_dir=tmp_path, browser=browser, job_dir=job_dir, now=NOW,
        force=True,
    )

    assert page.click_calls == [driver._SUBMIT_SELECTOR]
    assert result.submitted is True


def test_submit_already_submitted_force_still_enforces_approval(tmp_path):
    """`force=True` bypasses ONLY the already-submitted gate (driver.py:348), never the
    fresh-approval re-check (driver.py:358). SUBMITTED.json present + an EXPIRED marker must
    still hard-stop on the approval failure, not sail through on `force`."""
    job_dir = _job_dir(tmp_path)
    plan = _plan(job_dir)
    _write_marker(job_dir, expires_at=NOW - timedelta(seconds=1))
    (job_dir / driver.SUBMITTED_FILENAME).write_text("{}", encoding="utf-8")
    page = FakePage(required_field_keys=[])
    browser = FakeBrowser(page)

    result = driver.run_apply(
        GH_URL, plan, submit=True, screenshot_dir=tmp_path, browser=browser, job_dir=job_dir, now=NOW,
        force=True,
    )

    assert page.click_calls == []
    assert result.submitted is False
    assert "expired" in result.stopped_reason


def test_submit_happy_path_clicks_once_and_records(tmp_path):
    job_dir = _job_dir(tmp_path)
    plan = _plan(job_dir)
    _write_marker(job_dir, expires_at=NOW + timedelta(hours=1))
    page = FakePage(required_field_keys=["email", "why_us"])
    browser = FakeBrowser(page)

    result = driver.run_apply(
        GH_URL, plan, submit=True, screenshot_dir=tmp_path, browser=browser, job_dir=job_dir, now=NOW
    )

    assert page.click_calls == [driver._SUBMIT_SELECTOR]
    assert len(page.click_calls) == 1
    assert result.submitted is True

    submitted_path = job_dir / driver.SUBMITTED_FILENAME
    assert submitted_path.exists()
    submitted_doc = json.loads(submitted_path.read_text(encoding="utf-8"))
    assert submitted_doc["job_id"] == job_dir.name
    assert submitted_doc["url"] == GH_URL
    assert submitted_doc["submitted_at"] == NOW.isoformat()

    # Auto-revoke: the approval marker is gone after a successful submit.
    assert not (job_dir / driver.APPROVAL_FILENAME).exists()


def test_submit_unmapped_required_no_click(tmp_path):
    job_dir = _job_dir(tmp_path)
    plan = _plan(job_dir)
    _write_marker(job_dir, expires_at=NOW + timedelta(hours=1))
    page = FakePage(required_field_keys=["email", "why_us", "phone"])
    browser = FakeBrowser(page)

    result = driver.run_apply(
        GH_URL, plan, submit=True, screenshot_dir=tmp_path, browser=browser, job_dir=job_dir, now=NOW
    )

    assert page.click_calls == []
    assert result.submitted is False
    assert result.unmapped == ["phone"]
    # Neither side-effect happened: no double-apply marker, no revoke of a still-relevant approval.
    assert not (job_dir / driver.SUBMITTED_FILENAME).exists()
    assert (job_dir / driver.APPROVAL_FILENAME).exists()


def test_submit_host_guard_no_click(tmp_path):
    job_dir = _job_dir(tmp_path)
    plan = _plan(job_dir)
    _write_marker(job_dir, expires_at=NOW + timedelta(hours=1), url="https://jobs.lever.co/acme/123")
    page = FakePage(required_field_keys=[])
    browser = FakeBrowser(page)

    with pytest.raises(driver.HostError):
        driver.run_apply(
            "https://jobs.lever.co/acme/123", plan, submit=True, screenshot_dir=tmp_path,
            browser=browser, job_dir=job_dir, now=NOW,
        )

    assert page.click_calls == []
    assert page.goto_calls == []


def test_submit_requires_job_dir_and_now(tmp_path):
    job_dir = _job_dir(tmp_path)
    plan = _plan(job_dir)
    page = FakePage(required_field_keys=[])
    browser = FakeBrowser(page)

    with pytest.raises(ValueError):
        driver.run_apply(GH_URL, plan, submit=True, screenshot_dir=tmp_path, browser=browser)


def test_real_browser_never_launched(tmp_path, monkeypatch):
    def _sentinel():
        raise AssertionError("real browser must never launch in tests")

    monkeypatch.setattr(driver, "_build_browser", _sentinel)

    job_dir = _job_dir(tmp_path)
    plan = _plan(job_dir)
    _write_marker(job_dir, expires_at=NOW + timedelta(hours=1))
    page = FakePage(required_field_keys=["email", "why_us"])
    browser = FakeBrowser(page)

    driver.run_apply(
        GH_URL, plan, submit=True, screenshot_dir=tmp_path, browser=browser, job_dir=job_dir, now=NOW
    )
    # No assertion error raised => sentinel never triggered.


def test_check_fresh_approval_naive_tz_future_ok(tmp_path):
    job_dir = _job_dir(tmp_path)
    naive_future = (NOW + timedelta(hours=1)).replace(tzinfo=None)
    doc = {
        "job_id": job_dir.name,
        "url": GH_URL,
        "approved_at": (NOW - timedelta(hours=1)).isoformat(),
        "expires_at": naive_future.isoformat(),
        "approved_by": "human",
    }
    (job_dir / driver.APPROVAL_FILENAME).write_text(json.dumps(doc), encoding="utf-8")

    ok, reason = driver.check_fresh_approval(job_dir, GH_URL, now=NOW)

    assert ok is True
    assert reason == "fresh approval"


@pytest.mark.parametrize(
    "label,offset,expect_ok",
    [
        ("fresh", timedelta(hours=24), True),
        ("exactly_at_expiry", timedelta(0), False),
        ("expiry_plus_1s_past", timedelta(seconds=-1), False),
    ],
)
def test_check_fresh_approval_matches_hook_verdict(tmp_path, label, offset, expect_ok):
    """Fixture-table parity: `check_fresh_approval` must agree with the hook's
    `load_active_approvals` on identical marker shapes (ADR-0007 Â§4).

    This test cross-checks the real hook (`no_autosubmit.load_active_approvals`), which always
    reads the real wall clock â€” it has no `now=` seam. So, unlike the driver-only tests in this
    file, marker times here are derived from `datetime.now(timezone.utc)` taken fresh inside the
    test (the `tests/test_approval_parity.py` pattern), not the fixed module-level `NOW`. That
    keeps this assertion stable forever instead of expiring once the real clock passes a
    fixed-`NOW`-relative timestamp.
    """
    now = datetime.now(timezone.utc)
    job_id = f"2026-07-02__acme__qa-engineer__{label}"
    job_dir = tmp_path / "jobs" / job_id
    job_dir.mkdir(parents=True)
    doc = {
        "job_id": job_id,
        "url": GH_URL,
        "approved_at": (now - timedelta(hours=1)).isoformat(),
        "expires_at": (now + offset).isoformat(),
        "approved_by": "human",
    }
    (job_dir / driver.APPROVAL_FILENAME).write_text(json.dumps(doc), encoding="utf-8")

    driver_ok, _reason = driver.check_fresh_approval(job_dir, GH_URL, now=now)
    hook_active_ids = {a["job_id"] for a in no_autosubmit.load_active_approvals(tmp_path)}
    hook_ok = job_id in hook_active_ids

    assert driver_ok == hook_ok == expect_ok


def test_check_fresh_approval_missing_expires_at_matches_hook(tmp_path):
    """Hook cross-check â€” see the real-clock rationale on
    `test_check_fresh_approval_matches_hook_verdict`."""
    now = datetime.now(timezone.utc)
    job_id = "2026-07-02__acme__qa-engineer__missing-expires"
    job_dir = tmp_path / "jobs" / job_id
    job_dir.mkdir(parents=True)
    doc = {
        "job_id": job_id,
        "url": GH_URL,
        "approved_at": (now - timedelta(hours=1)).isoformat(),
        "approved_by": "human",
    }
    (job_dir / driver.APPROVAL_FILENAME).write_text(json.dumps(doc), encoding="utf-8")

    driver_ok, _reason = driver.check_fresh_approval(job_dir, GH_URL, now=now)
    hook_active_ids = {a["job_id"] for a in no_autosubmit.load_active_approvals(tmp_path)}

    assert driver_ok is False
    assert job_id not in hook_active_ids


@pytest.mark.parametrize(
    "label,make_body",
    [
        ("malformed-json", lambda job_id, now: "{this is not valid json"),
        (
            "non-date-expires-at",
            lambda job_id, now: json.dumps(
                {
                    "job_id": job_id,
                    "url": GH_URL,
                    "approved_at": (now - timedelta(hours=1)).isoformat(),
                    "expires_at": "not-a-date",
                    "approved_by": "human",
                }
            ),
        ),
    ],
    ids=["malformed-json", "non-date-expires-at"],
)
def test_check_fresh_approval_fail_closed_matches_hook(tmp_path, label, make_body):
    """Both readers must fail closed on an unparseable marker body: a marker file whose bytes
    aren't valid JSON, and a marker whose `expires_at` isn't a parseable date string. Hook
    cross-check â€” see the real-clock rationale on
    `test_check_fresh_approval_matches_hook_verdict`."""
    now = datetime.now(timezone.utc)
    job_id = f"2026-07-02__acme__qa-engineer__{label}"
    job_dir = tmp_path / "jobs" / job_id
    job_dir.mkdir(parents=True)
    (job_dir / driver.APPROVAL_FILENAME).write_text(make_body(job_id, now), encoding="utf-8")

    driver_ok, _reason = driver.check_fresh_approval(job_dir, GH_URL, now=now)
    hook_active_ids = {a["job_id"] for a in no_autosubmit.load_active_approvals(tmp_path)}

    assert driver_ok is False
    assert job_id not in hook_active_ids


def test_check_fresh_approval_naive_tz_future_matches_hook(tmp_path):
    """Cross-check the naive-tz-future case (already covered driver-only at
    `test_check_fresh_approval_naive_tz_future_ok`) against the hook's own naive-tz
    normalization. Hook cross-check â€” see the real-clock rationale on
    `test_check_fresh_approval_matches_hook_verdict`."""
    now = datetime.now(timezone.utc)
    job_id = "2026-07-02__acme__qa-engineer__naive-tz-future"
    job_dir = tmp_path / "jobs" / job_id
    job_dir.mkdir(parents=True)
    naive_future = (now + timedelta(hours=24)).replace(tzinfo=None)
    doc = {
        "job_id": job_id,
        "url": GH_URL,
        "approved_at": (now - timedelta(hours=1)).isoformat(),
        "expires_at": naive_future.isoformat(),
        "approved_by": "human",
    }
    (job_dir / driver.APPROVAL_FILENAME).write_text(json.dumps(doc), encoding="utf-8")

    driver_ok, _reason = driver.check_fresh_approval(job_dir, GH_URL, now=now)
    hook_active_ids = {a["job_id"] for a in no_autosubmit.load_active_approvals(tmp_path)}

    assert driver_ok is True
    assert job_id in hook_active_ids


def test_check_fresh_approval_naive_tz_past_matches_hook(tmp_path):
    """Naive-tz-past counterpart: both readers must refuse a naive `expires_at` that has
    already passed. Hook cross-check â€” see the real-clock rationale on
    `test_check_fresh_approval_matches_hook_verdict`."""
    now = datetime.now(timezone.utc)
    job_id = "2026-07-02__acme__qa-engineer__naive-tz-past"
    job_dir = tmp_path / "jobs" / job_id
    job_dir.mkdir(parents=True)
    naive_past = (now - timedelta(hours=1)).replace(tzinfo=None)
    doc = {
        "job_id": job_id,
        "url": GH_URL,
        "approved_at": (now - timedelta(hours=2)).isoformat(),
        "expires_at": naive_past.isoformat(),
        "approved_by": "human",
    }
    (job_dir / driver.APPROVAL_FILENAME).write_text(json.dumps(doc), encoding="utf-8")

    driver_ok, _reason = driver.check_fresh_approval(job_dir, GH_URL, now=now)
    hook_active_ids = {a["job_id"] for a in no_autosubmit.load_active_approvals(tmp_path)}

    assert driver_ok is False
    assert job_id not in hook_active_ids


def test_check_fresh_approval_empty_marker_url_is_lenient(tmp_path):
    """A marker with `url: ""` never positively rejects on emptiness (driver.py:250-251,
    mirroring the hook's `matching_approval`) â€” a fresh, empty-url marker is honored."""
    job_dir = _job_dir(tmp_path)
    _write_marker(job_dir, expires_at=NOW + timedelta(hours=1), url="")

    ok, reason = driver.check_fresh_approval(job_dir, GH_URL, now=NOW)

    assert ok is True
    assert reason == "fresh approval"
