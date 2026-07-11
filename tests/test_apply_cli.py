"""Tests for `scripts/apply_greenhouse.py` (ADR-0007 slice S6) â€” the thin CLI wrapper.

This module only wires `main(argv)` to `apply.driver`; it adds no gate logic of its own, so these
tests assert exit codes, stdout/stderr contract, and passthrough of `--submit`/`--force`, not the
gate semantics themselves (those are covered in `tests/test_apply_driver.py`,
`tests/test_apply_run.py`, `tests/test_apply_submit.py`).

No test in this module invokes the CLI through a subprocess/shell (that would be a submit-shaped
Bash command the `no_autosubmit.py` hook would block) â€” every call goes through `main(argv, ...)`
in-process. No test launches a real browser or touches the network: every call injects a
`FakeBrowser`/`FakePage`, and one test asserts the real `driver._build_browser` is never invoked
via a monkeypatched sentinel.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import apply_greenhouse
from apply import driver

GH_URL = "https://boards.greenhouse.io/acme/jobs/123"
NON_GH_URL = "https://jobs.lever.co/acme/123"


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


def _make_job(tmp_path, job_id: str = "2026-01-01__acme__ai-engineer", url: str = GH_URL):
    """Set up an isolated jobs_root/profile_root pair with one job dir, meta.json,
    apply_answers.json, and a resume upload. Returns (jobs_root, profile_root, job_dir)."""
    jobs_root = tmp_path / "jobs"
    job_dir = jobs_root / job_id
    job_dir.mkdir(parents=True)

    (job_dir / "meta.json").write_text(json.dumps({"id": job_id, "url": url}), encoding="utf-8")

    resume = job_dir / "resume.pdf"
    resume.write_text("resume bytes", encoding="utf-8")

    answers = {
        "fields": {
            "email": {"value": "a@example.com", "source": "human"},
            "why_us": {"value": "Because X", "source": "human"},
        },
        "resume": "resume.pdf",
    }
    (job_dir / "apply_answers.json").write_text(json.dumps(answers), encoding="utf-8")

    profile_root = tmp_path / "profile"
    profile_root.mkdir()

    return jobs_root, profile_root, job_dir


def _base_argv(job_id: str, jobs_root: Path, profile_root: Path) -> list[str]:
    return [
        job_id,
        "--jobs-root", str(jobs_root),
        "--profile-root", str(profile_root),
    ]


def _write_marker(job_dir: Path, *, expires_at: datetime, url: str = GH_URL) -> None:
    doc = {
        "job_id": job_dir.name,
        "url": url,
        "approved_at": (expires_at - timedelta(hours=23)).isoformat(),
        "expires_at": expires_at.isoformat(),
        "approved_by": "human",
        "note": "",
    }
    (job_dir / driver.APPROVAL_FILENAME).write_text(json.dumps(doc), encoding="utf-8")


def test_review_mode_happy_path(tmp_path, capsys):
    job_id = "2026-01-01__acme__ai-engineer"
    jobs_root, profile_root, job_dir = _make_job(tmp_path, job_id)
    page = FakePage(required_field_keys=["email", "why_us"])
    browser = FakeBrowser(page)

    exit_code = apply_greenhouse.main(_base_argv(job_id, jobs_root, profile_root), browser=browser)
    out = capsys.readouterr()

    assert exit_code == 0
    payload = json.loads(out.out)
    assert payload["job_id"] == job_id
    assert payload["url"] == GH_URL
    assert payload["filled"] is True
    assert payload["submitted"] is False
    assert payload["unmapped"] == []
    assert payload["screenshot"] is not None
    assert Path(payload["screenshot"]).exists()
    assert page.click_calls == []


def test_submit_without_approval_marker_exit_1(tmp_path, capsys):
    job_id = "2026-01-01__acme__ai-engineer"
    jobs_root, profile_root, job_dir = _make_job(tmp_path, job_id)
    page = FakePage(required_field_keys=["email", "why_us"])
    browser = FakeBrowser(page)

    argv = _base_argv(job_id, jobs_root, profile_root) + ["--submit"]
    exit_code = apply_greenhouse.main(argv, browser=browser)
    out = capsys.readouterr()

    assert exit_code == 1
    assert out.err.strip() != ""
    assert "approval" in out.err.lower()
    assert page.click_calls == []
    assert not (job_dir / driver.SUBMITTED_FILENAME).exists()


def test_submit_with_fresh_marker_succeeds(tmp_path, capsys):
    job_id = "2026-01-01__acme__ai-engineer"
    jobs_root, profile_root, job_dir = _make_job(tmp_path, job_id)
    # main() uses the real wall clock (datetime.now(timezone.utc)), so the marker must be
    # freshly stamped relative to real now, not an injected fixed NOW.
    _write_marker(job_dir, expires_at=datetime.now(timezone.utc) + timedelta(hours=1))
    page = FakePage(required_field_keys=["email", "why_us"])
    browser = FakeBrowser(page)

    argv = _base_argv(job_id, jobs_root, profile_root) + ["--submit"]
    exit_code = apply_greenhouse.main(argv, browser=browser)
    out = capsys.readouterr()

    assert exit_code == 0
    payload = json.loads(out.out)
    assert payload["submitted"] is True
    assert page.click_calls == [driver._SUBMIT_SELECTOR]
    assert (job_dir / driver.SUBMITTED_FILENAME).exists()
    # Auto-revoke: the approval marker is gone after a successful submit.
    assert not (job_dir / driver.APPROVAL_FILENAME).exists()


def test_unmapped_required_exit_1_review_mode(tmp_path, capsys):
    job_id = "2026-01-01__acme__ai-engineer"
    jobs_root, profile_root, job_dir = _make_job(tmp_path, job_id)
    page = FakePage(required_field_keys=["email", "why_us", "phone"])
    browser = FakeBrowser(page)

    exit_code = apply_greenhouse.main(_base_argv(job_id, jobs_root, profile_root), browser=browser)
    out = capsys.readouterr()

    assert exit_code == 1
    assert "phone" in out.err
    assert page.fill_calls == {}
    assert page.click_calls == []


def test_unmapped_required_exit_1_submit_mode(tmp_path, capsys):
    job_id = "2026-01-01__acme__ai-engineer"
    jobs_root, profile_root, job_dir = _make_job(tmp_path, job_id)
    _write_marker(job_dir, expires_at=datetime.now(timezone.utc) + timedelta(hours=1))
    page = FakePage(required_field_keys=["email", "why_us", "phone"])
    browser = FakeBrowser(page)

    argv = _base_argv(job_id, jobs_root, profile_root) + ["--submit"]
    exit_code = apply_greenhouse.main(argv, browser=browser)
    out = capsys.readouterr()

    assert exit_code == 1
    assert "phone" in out.err
    assert page.click_calls == []
    assert not (job_dir / driver.SUBMITTED_FILENAME).exists()


def test_missing_answers_file_exit_1(tmp_path, capsys):
    job_id = "2026-01-01__acme__ai-engineer"
    jobs_root, profile_root, job_dir = _make_job(tmp_path, job_id)
    (job_dir / "apply_answers.json").unlink()
    page = FakePage(required_field_keys=[])
    browser = FakeBrowser(page)

    exit_code = apply_greenhouse.main(_base_argv(job_id, jobs_root, profile_root), browser=browser)
    out = capsys.readouterr()

    assert exit_code == 1
    assert "answers" in out.err.lower()
    assert page.goto_calls == []


def test_bad_host_url_exit_1(tmp_path, capsys):
    job_id = "2026-01-01__acme__ai-engineer"
    jobs_root, profile_root, job_dir = _make_job(tmp_path, job_id, url=NON_GH_URL)
    page = FakePage(required_field_keys=[])
    browser = FakeBrowser(page)

    exit_code = apply_greenhouse.main(_base_argv(job_id, jobs_root, profile_root), browser=browser)
    out = capsys.readouterr()

    assert exit_code == 1
    assert out.err.strip() != ""
    assert page.goto_calls == []


def test_missing_job_dir_exit_1(tmp_path, capsys):
    jobs_root = tmp_path / "jobs"
    jobs_root.mkdir()
    profile_root = tmp_path / "profile"
    profile_root.mkdir()
    page = FakePage(required_field_keys=[])
    browser = FakeBrowser(page)

    exit_code = apply_greenhouse.main(
        _base_argv("does-not-exist__acme__role", jobs_root, profile_root), browser=browser
    )
    out = capsys.readouterr()

    assert exit_code == 1
    assert "job dir" in out.err.lower()
    assert page.goto_calls == []


def test_force_overrides_double_apply_guard(tmp_path, capsys):
    job_id = "2026-01-01__acme__ai-engineer"
    jobs_root, profile_root, job_dir = _make_job(tmp_path, job_id)
    _write_marker(job_dir, expires_at=datetime.now(timezone.utc) + timedelta(hours=1))
    (job_dir / driver.SUBMITTED_FILENAME).write_text("{}", encoding="utf-8")
    page = FakePage(required_field_keys=["email", "why_us"])
    browser = FakeBrowser(page)

    argv = _base_argv(job_id, jobs_root, profile_root) + ["--submit", "--force"]
    exit_code = apply_greenhouse.main(argv, browser=browser)
    out = capsys.readouterr()

    assert exit_code == 0
    payload = json.loads(out.out)
    assert payload["submitted"] is True
    assert page.click_calls == [driver._SUBMIT_SELECTOR]


def test_submit_without_force_blocked_by_double_apply_guard(tmp_path, capsys):
    job_id = "2026-01-01__acme__ai-engineer"
    jobs_root, profile_root, job_dir = _make_job(tmp_path, job_id)
    _write_marker(job_dir, expires_at=datetime.now(timezone.utc) + timedelta(hours=1))
    (job_dir / driver.SUBMITTED_FILENAME).write_text("{}", encoding="utf-8")
    page = FakePage(required_field_keys=["email", "why_us"])
    browser = FakeBrowser(page)

    argv = _base_argv(job_id, jobs_root, profile_root) + ["--submit"]
    exit_code = apply_greenhouse.main(argv, browser=browser)
    out = capsys.readouterr()

    assert exit_code == 1
    assert "already submitted" in out.err.lower()
    assert page.click_calls == []


def test_real_browser_never_launched(tmp_path, monkeypatch, capsys):
    def _sentinel():
        raise AssertionError("real browser must never launch in tests")

    monkeypatch.setattr(driver, "_build_browser", _sentinel)

    job_id = "2026-01-01__acme__ai-engineer"
    jobs_root, profile_root, job_dir = _make_job(tmp_path, job_id)
    page = FakePage(required_field_keys=["email", "why_us"])
    browser = FakeBrowser(page)

    exit_code = apply_greenhouse.main(_base_argv(job_id, jobs_root, profile_root), browser=browser)

    assert exit_code == 0
    # No assertion error raised => sentinel never triggered.
