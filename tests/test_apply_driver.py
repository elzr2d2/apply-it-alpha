"""Tests for scripts/apply/driver.py â€” the ADR-0007 slice-2 truthfulness core.

Pure logic only: no browser, no network, no subprocess. Every helper here only ever *reads* a
tmp_path job dir to check file existence; tests assert no unexpected files are written.
"""
from __future__ import annotations

from apply import driver


def _make_job(tmp_path, job_id: str = "2026-01-01__acme__ai-engineer"):
    job_dir = tmp_path / "jobs" / job_id
    job_dir.mkdir(parents=True)
    return job_dir


def _make_profile_root(tmp_path):
    profile_root = tmp_path / "profile"
    profile_root.mkdir()
    return profile_root


def _snapshot(job_dir):
    """All file paths under job_dir, for before/after purity comparison."""
    return sorted(p.relative_to(job_dir) for p in job_dir.rglob("*"))


# --- validate_answers ---------------------------------------------------------------------


def test_validate_answers_all_sources_exist_returns_plan(tmp_path):
    job_dir = _make_job(tmp_path)
    profile_root = _make_profile_root(tmp_path)
    (job_dir / "cover_letter.md").write_text("Dear hiring manager", encoding="utf-8")
    (job_dir / "resume.pdf").write_text("resume bytes", encoding="utf-8")
    (job_dir / "cover_letter_file.pdf").write_text("letter bytes", encoding="utf-8")

    answers = {
        "fields": {
            "why_us": {"value": "Because X", "source": "cover_letter.md"},
        },
        "resume": "resume.pdf",
        "cover_letter": "cover_letter_file.pdf",
    }

    before = _snapshot(job_dir)
    plan = driver.validate_answers(answers, job_dir, profile_root=profile_root)
    after = _snapshot(job_dir)

    assert plan.fields == {"why_us": "Because X"}
    assert plan.uploads["resume"] == job_dir / "resume.pdf"
    assert plan.uploads["cover_letter"] == job_dir / "cover_letter_file.pdf"
    assert before == after  # pure: no files written


def test_validate_answers_dangling_source_raises(tmp_path):
    job_dir = _make_job(tmp_path)
    profile_root = _make_profile_root(tmp_path)
    answers = {
        "fields": {
            "why_us": {"value": "Because X", "source": "does_not_exist.md"},
        }
    }
    try:
        driver.validate_answers(answers, job_dir, profile_root=profile_root)
        assert False, "expected AnswersError"
    except driver.AnswersError as exc:
        assert "why_us" in str(exc)
        assert "does_not_exist.md" in str(exc)


def test_validate_answers_empty_value_raises(tmp_path):
    job_dir = _make_job(tmp_path)
    profile_root = _make_profile_root(tmp_path)
    (job_dir / "cover_letter.md").write_text("text", encoding="utf-8")
    answers = {
        "fields": {
            "why_us": {"value": "", "source": "cover_letter.md"},
        }
    }
    try:
        driver.validate_answers(answers, job_dir, profile_root=profile_root)
        assert False, "expected AnswersError"
    except driver.AnswersError as exc:
        assert "why_us" in str(exc)


def test_validate_answers_source_human_allowed_no_path_check(tmp_path):
    job_dir = _make_job(tmp_path)
    profile_root = _make_profile_root(tmp_path)
    answers = {
        "fields": {
            "full_name": {"value": "Alex Example", "source": "human"},
        }
    }
    plan = driver.validate_answers(answers, job_dir, profile_root=profile_root)
    assert plan.fields == {"full_name": "Alex Example"}


def test_validate_answers_profile_source_resolves_under_profile_root(tmp_path):
    job_dir = _make_job(tmp_path)
    profile_root = _make_profile_root(tmp_path)
    (profile_root / "preferences.yaml").write_text("location: remote", encoding="utf-8")
    answers = {
        "fields": {
            "location": {"value": "Remote", "source": "profile/preferences.yaml"},
        }
    }
    plan = driver.validate_answers(answers, job_dir, profile_root=profile_root)
    assert plan.fields == {"location": "Remote"}


def test_validate_answers_present_but_missing_resume_raises(tmp_path):
    job_dir = _make_job(tmp_path)
    profile_root = _make_profile_root(tmp_path)
    answers = {"fields": {}, "resume": "resume.pdf"}
    try:
        driver.validate_answers(answers, job_dir, profile_root=profile_root)
        assert False, "expected AnswersError"
    except driver.AnswersError as exc:
        assert "resume" in str(exc)


def test_validate_answers_absent_resume_key_is_ok(tmp_path):
    job_dir = _make_job(tmp_path)
    profile_root = _make_profile_root(tmp_path)
    answers = {"fields": {}}
    plan = driver.validate_answers(answers, job_dir, profile_root=profile_root)
    assert "resume" not in plan.uploads
    assert "cover_letter" not in plan.uploads


def test_validate_answers_is_pure_no_files_written(tmp_path):
    job_dir = _make_job(tmp_path)
    profile_root = _make_profile_root(tmp_path)
    (job_dir / "cover_letter.md").write_text("text", encoding="utf-8")
    answers = {
        "fields": {"why_us": {"value": "Because X", "source": "cover_letter.md"}},
    }
    before = _snapshot(job_dir)
    driver.validate_answers(answers, job_dir, profile_root=profile_root)
    after = _snapshot(job_dir)
    assert before == after


# --- unmapped_required ----------------------------------------------------------------------


def test_unmapped_required_all_mapped_returns_empty():
    answers = {
        "fields": {
            "email": {"value": "a@example.com", "source": "human"},
            "phone": {"value": "555-1234", "source": "human"},
        }
    }
    assert driver.unmapped_required(["email", "phone"], answers) == []


def test_unmapped_required_one_missing_returned():
    answers = {
        "fields": {
            "email": {"value": "a@example.com", "source": "human"},
        }
    }
    assert driver.unmapped_required(["email", "phone"], answers) == ["phone"]


def test_unmapped_required_mapped_but_empty_value_is_unmapped():
    answers = {
        "fields": {
            "email": {"value": "a@example.com", "source": "human"},
            "phone": {"value": "", "source": "human"},
        }
    }
    assert driver.unmapped_required(["email", "phone"], answers) == ["phone"]


def test_unmapped_required_extra_non_required_fields_ignored():
    answers = {
        "fields": {
            "email": {"value": "a@example.com", "source": "human"},
            "extra_field": {"value": "whatever", "source": "human"},
        }
    }
    assert driver.unmapped_required(["email"], answers) == []


def test_unmapped_required_sorted():
    answers = {"fields": {}}
    assert driver.unmapped_required(["zeta", "alpha"], answers) == ["alpha", "zeta"]


# --- require_greenhouse_host -----------------------------------------------------------------


def test_greenhouse_host_ok():
    driver.require_greenhouse_host("https://boards.greenhouse.io/acme/jobs/123")
    driver.require_greenhouse_host("https://job-boards.greenhouse.io/acme/jobs/456")


def test_non_greenhouse_host_refused():
    try:
        driver.require_greenhouse_host("https://jobs.lever.co/acme/123")
        assert False, "expected HostError"
    except driver.HostError as exc:
        assert "not a Greenhouse" in str(exc)


def test_denylisted_linkedin_refused():
    try:
        driver.require_greenhouse_host("https://jobs.linkedin.com/view/123")
        assert False, "expected HostError"
    except driver.HostError as exc:
        assert "permanently excluded" in str(exc)


def test_denylisted_google_refused():
    try:
        driver.require_greenhouse_host("https://www.google.com/search?q=jobs")
        assert False, "expected HostError"
    except driver.HostError as exc:
        assert "permanently excluded" in str(exc)


def test_denylist_checked_before_allowlist():
    # linkedin.com is denylisted and also not a Greenhouse host; the denylist message must win.
    try:
        driver.require_greenhouse_host("https://jobs.linkedin.com/view/123")
        assert False, "expected HostError"
    except driver.HostError as exc:
        assert "permanently excluded" in str(exc)
        assert "not a Greenhouse" not in str(exc)


def test_lookalike_host_not_matched():
    try:
        driver.require_greenhouse_host("https://boards.greenhouse.io.evil.com/acme/123")
        assert False, "expected HostError"
    except driver.HostError as exc:
        assert "not a Greenhouse" in str(exc)
