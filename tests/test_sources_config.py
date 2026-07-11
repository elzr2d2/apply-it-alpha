"""Tests for scripts/sources/config.py — .env parsing, os.environ overlay, quota resolution.

Uses a temp .env under tmp_path and monkeypatch.setenv/delenv; never reads/writes the real
repo .env.
"""
from __future__ import annotations

import pytest

from sources import config


def _write_env(tmp_path, text):
    p = tmp_path / ".env"
    p.write_text(text)
    return p


# --- load_secrets --------------------------------------------------------------

def test_load_secrets_reads_both_keys_from_env_file(tmp_path, monkeypatch):
    monkeypatch.delenv("GOOGLE_CSE_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_CSE_CX", raising=False)
    env_path = _write_env(
        tmp_path,
        "# comment\n\nGOOGLE_CSE_KEY=abc123\nGOOGLE_CSE_CX=cx-456\n",
    )
    assert config.load_secrets(env_path) == ("abc123", "cx-456")


def test_load_secrets_strips_matching_quotes_and_skips_blanks_and_comments(tmp_path, monkeypatch):
    monkeypatch.delenv("GOOGLE_CSE_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_CSE_CX", raising=False)
    env_path = _write_env(
        tmp_path,
        '# header\nGOOGLE_CSE_KEY="quoted-key"\n\nGOOGLE_CSE_CX=\'quoted-cx\'\n# trailing\n',
    )
    assert config.load_secrets(env_path) == ("quoted-key", "quoted-cx")


def test_os_environ_overlays_and_wins_over_env_file(tmp_path, monkeypatch):
    env_path = _write_env(tmp_path, "GOOGLE_CSE_KEY=file-key\nGOOGLE_CSE_CX=file-cx\n")
    monkeypatch.setenv("GOOGLE_CSE_KEY", "shell-key")
    monkeypatch.delenv("GOOGLE_CSE_CX", raising=False)
    assert config.load_secrets(env_path) == ("shell-key", "file-cx")


def test_missing_keys_raises_actionable_error_naming_both_vars_and_env_path(tmp_path, monkeypatch):
    monkeypatch.delenv("GOOGLE_CSE_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_CSE_CX", raising=False)
    env_path = tmp_path / ".env"  # does not exist at all

    with pytest.raises(RuntimeError) as excinfo:
        config.load_secrets(env_path)

    message = str(excinfo.value)
    assert "GOOGLE_CSE_KEY" in message
    assert "GOOGLE_CSE_CX" in message
    assert str(env_path) in message


def test_missing_one_key_names_only_that_key(tmp_path, monkeypatch):
    monkeypatch.delenv("GOOGLE_CSE_CX", raising=False)
    env_path = _write_env(tmp_path, "GOOGLE_CSE_KEY=abc123\n")
    monkeypatch.setenv("GOOGLE_CSE_KEY", "abc123")

    with pytest.raises(RuntimeError) as excinfo:
        config.load_secrets(env_path)

    message = str(excinfo.value)
    assert "GOOGLE_CSE_CX" in message
    assert "GOOGLE_CSE_KEY" not in message


# --- daily_quota ----------------------------------------------------------------

def test_daily_quota_defaults_to_100_when_unset(monkeypatch):
    monkeypatch.delenv("GOOGLE_CSE_DAILY_QUOTA", raising=False)
    assert config.daily_quota() == 100


def test_daily_quota_respects_env_override(monkeypatch):
    monkeypatch.setenv("GOOGLE_CSE_DAILY_QUOTA", "250")
    assert config.daily_quota() == 250


def test_daily_quota_blank_env_falls_back_to_default(monkeypatch):
    monkeypatch.setenv("GOOGLE_CSE_DAILY_QUOTA", "   ")
    assert config.daily_quota() == 100


def test_daily_quota_non_numeric_raises(monkeypatch):
    monkeypatch.setenv("GOOGLE_CSE_DAILY_QUOTA", "not-a-number")
    with pytest.raises(ValueError):
        config.daily_quota()


def test_daily_quota_reads_env_file_when_os_environ_unset(tmp_path, monkeypatch):
    monkeypatch.delenv("GOOGLE_CSE_DAILY_QUOTA", raising=False)
    env_path = _write_env(tmp_path, "GOOGLE_CSE_DAILY_QUOTA=250\n")
    assert config.daily_quota(env_path) == 250


def test_daily_quota_os_environ_overlays_and_wins_over_env_file(tmp_path, monkeypatch):
    env_path = _write_env(tmp_path, "GOOGLE_CSE_DAILY_QUOTA=250\n")
    monkeypatch.setenv("GOOGLE_CSE_DAILY_QUOTA", "500")
    assert config.daily_quota(env_path) == 500


def test_daily_quota_missing_env_path_key_falls_back_to_default(tmp_path, monkeypatch):
    monkeypatch.delenv("GOOGLE_CSE_DAILY_QUOTA", raising=False)
    env_path = _write_env(tmp_path, "GOOGLE_CSE_KEY=abc123\n")  # no quota line at all
    assert config.daily_quota(env_path) == 100


def test_daily_quota_without_env_path_ignores_a_real_env_file(tmp_path, monkeypatch):
    # Without an explicit env_path, daily_quota() must not silently read some other .env off
    # disk (e.g. one sitting in the current working directory) — only a real os.environ variable
    # (or the default) is honored.
    monkeypatch.delenv("GOOGLE_CSE_DAILY_QUOTA", raising=False)
    _write_env(tmp_path, "GOOGLE_CSE_DAILY_QUOTA=999\n")
    monkeypatch.chdir(tmp_path)
    assert config.daily_quota() == 100


# --- render_daily_cap (ADR-0005) -------------------------------------------------

def test_render_daily_cap_defaults_to_30_when_unset(monkeypatch):
    monkeypatch.delenv("RENDER_DAILY_CAP", raising=False)
    assert config.render_daily_cap() == 30


def test_render_daily_cap_respects_env_override(monkeypatch):
    monkeypatch.setenv("RENDER_DAILY_CAP", "50")
    assert config.render_daily_cap() == 50


def test_render_daily_cap_reads_env_file_when_os_environ_unset(tmp_path, monkeypatch):
    monkeypatch.delenv("RENDER_DAILY_CAP", raising=False)
    env_path = _write_env(tmp_path, "RENDER_DAILY_CAP=45\n")
    assert config.render_daily_cap(env_path) == 45


def test_render_daily_cap_non_numeric_raises(monkeypatch):
    monkeypatch.setenv("RENDER_DAILY_CAP", "not-a-number")
    with pytest.raises(ValueError):
        config.render_daily_cap()


# --- ats_render_allowlist (ADR-0005 §3) ------------------------------------------

def test_ats_render_allowlist_defaults_include_comeet_and_both_greenhouse_hosts(monkeypatch):
    monkeypatch.delenv("RENDER_ALLOWLIST", raising=False)
    allowlist = config.ats_render_allowlist()
    assert allowlist == {"comeet.com", "boards.greenhouse.io", "job-boards.greenhouse.io"}


def test_ats_render_allowlist_strips_denylisted_hosts_even_when_configured(monkeypatch):
    monkeypatch.setenv(
        "RENDER_ALLOWLIST", "comeet.com,linkedin.com,jobs.linkedin.com,GOOGLE.COM"
    )
    allowlist = config.ats_render_allowlist()
    assert allowlist == {"comeet.com"}
    assert "linkedin.com" not in allowlist
    assert "jobs.linkedin.com" not in allowlist
    assert "google.com" not in allowlist


def test_ats_render_allowlist_denylist_wins_via_env_file(tmp_path, monkeypatch):
    monkeypatch.delenv("RENDER_ALLOWLIST", raising=False)
    env_path = _write_env(
        tmp_path, "RENDER_ALLOWLIST=comeet.com,boards.greenhouse.io,linkedin.com\n"
    )
    allowlist = config.ats_render_allowlist(env_path)
    assert allowlist == {"comeet.com", "boards.greenhouse.io"}


def test_ats_render_allowlist_os_environ_overlays_and_wins_over_env_file(tmp_path, monkeypatch):
    env_path = _write_env(tmp_path, "RENDER_ALLOWLIST=comeet.com\n")
    monkeypatch.setenv("RENDER_ALLOWLIST", "boards.greenhouse.io")
    assert config.ats_render_allowlist(env_path) == {"boards.greenhouse.io"}
