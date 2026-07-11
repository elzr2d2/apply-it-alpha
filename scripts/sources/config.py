"""Secrets and quota config for the LinkedIn dork source. No AI calls, no network.

`.env` is not auto-loaded anywhere in this repo (plan grounded facts) — this module is the
one place that parses it, and only for this source. Every function takes an explicit path
(no module-level ROOT), so tests point at a temp `.env` instead of the real one.
"""
from __future__ import annotations

import os
from pathlib import Path

GOOGLE_CSE_KEY = "GOOGLE_CSE_KEY"
GOOGLE_CSE_CX = "GOOGLE_CSE_CX"
DAILY_QUOTA_ENV = "GOOGLE_CSE_DAILY_QUOTA"
DEFAULT_DAILY_QUOTA = 100

RENDER_DAILY_CAP_ENV = "RENDER_DAILY_CAP"
DEFAULT_RENDER_CAP = 30
RENDER_ALLOWLIST_ENV = "RENDER_ALLOWLIST"

# ADR-0005 §3: permanently excluded from headless rendering, cannot be added by config.
RENDER_DENYLIST = frozenset({"linkedin.com", "google.com"})

# ADR-0005 §3: initial ATS render allowlist — Comeet and Greenhouse hosts already used by
# scripts/sources/comeet.py and scripts/sources/greenhouse.py.
DEFAULT_RENDER_ALLOWLIST = frozenset(
    {"comeet.com", "boards.greenhouse.io", "job-boards.greenhouse.io"}
)


def _parse_env_file(env_path: Path) -> dict[str, str]:
    """Minimal `.env` parser: `KEY=VALUE` lines only; blank lines and lines starting with `#`
    are skipped; a matching pair of surrounding single or double quotes around the value is
    stripped. Returns an empty dict if `env_path` doesn't exist (missing `.env` is not itself
    an error here — `load_secrets` decides whether the resulting keys are actually missing).
    """
    values: dict[str, str] = {}
    if not env_path.exists():
        return values
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, raw_value = line.partition("=")
        key = key.strip()
        value = raw_value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key:
            values[key] = value
    return values


def load_secrets(env_path: Path | str) -> tuple[str, str]:
    """Resolve (GOOGLE_CSE_KEY, GOOGLE_CSE_CX).

    `.env` at `env_path` is parsed first; any same-named `os.environ` variable then overlays
    (takes precedence over) the `.env` value, so a real shell/CI environment variable wins over
    a checked-out `.env` file. Raises RuntimeError naming every still-missing variable and the
    `.env` path if either key is missing after the overlay — no partial run (ADR-0004 §4).
    """
    env_path = Path(env_path)
    values = _parse_env_file(env_path)
    for name in (GOOGLE_CSE_KEY, GOOGLE_CSE_CX):
        if name in os.environ:
            values[name] = os.environ[name]

    key = values.get(GOOGLE_CSE_KEY)
    cx = values.get(GOOGLE_CSE_CX)
    missing = [name for name, val in ((GOOGLE_CSE_KEY, key), (GOOGLE_CSE_CX, cx)) if not val]
    if missing:
        raise RuntimeError(
            f"missing required secret(s) {', '.join(missing)}. Set them in {env_path} "
            f"or export them as environment variables."
        )
    return key, cx  # type: ignore[return-value]


def daily_quota(env_path: Path | str | None = None) -> int:
    """Daily CSE quota cap.

    Precedence (same overlay order as `load_secrets`): an `os.environ[GOOGLE_CSE_DAILY_QUOTA]`
    value always wins if set and non-blank; otherwise, if `env_path` is given, the same key is
    read from that `.env` file; otherwise falls back to the Google free-tier default of 100
    (ADR-0004 §3). Passing `env_path` is required to honor a `.env`-only override — this
    function does not guess at a repo-root `.env` (no module-level ROOT, per this module's
    docstring). A set-but-non-numeric value (from either source) raises ValueError — an explicit
    misconfiguration error rather than a silently wrong default.
    """
    raw = os.environ.get(DAILY_QUOTA_ENV)
    if raw is None and env_path is not None:
        raw = _parse_env_file(Path(env_path)).get(DAILY_QUOTA_ENV)
    if raw is None or not raw.strip():
        return DEFAULT_DAILY_QUOTA
    return int(raw.strip())


def render_daily_cap(env_path: Path | str | None = None) -> int:
    """Daily headless-render cap (ADR-0005 §4).

    Precedence (same overlay order as `daily_quota`): an `os.environ[RENDER_DAILY_CAP]` value
    always wins if set and non-blank; otherwise, if `env_path` is given, the same key is read
    from that `.env` file; otherwise falls back to `DEFAULT_RENDER_CAP` (30). Passing `env_path`
    is required to honor a `.env`-only override — this function does not guess at a repo-root
    `.env` (no module-level ROOT). A set-but-non-numeric value raises ValueError.
    """
    raw = os.environ.get(RENDER_DAILY_CAP_ENV)
    if raw is None and env_path is not None:
        raw = _parse_env_file(Path(env_path)).get(RENDER_DAILY_CAP_ENV)
    if raw is None or not raw.strip():
        return DEFAULT_RENDER_CAP
    return int(raw.strip())


def _is_denylisted_host(host: str) -> bool:
    """True if `host` is exactly a denylisted host or a subdomain of one (exact-or-subdomain
    match, same style as `sources/comeet.py`'s host recognition — never a substring match, so
    look-alike hosts like `linkedin.com.evil.io` are not mistakenly matched or excluded).
    """
    return any(host == denied or host.endswith("." + denied) for denied in RENDER_DENYLIST)


def ats_render_allowlist(env_path: Path | str | None = None) -> frozenset[str]:
    """Resolve the ATS host allowlist permitted for headless rendering (ADR-0005 §3).

    Precedence (same overlay order as `daily_quota`): an `os.environ[RENDER_ALLOWLIST]` value
    (comma-separated hosts) always wins if set and non-blank; otherwise, if `env_path` is given,
    the same key is read from that `.env` file; otherwise falls back to
    `DEFAULT_RENDER_ALLOWLIST`. Every host is lowercased. `RENDER_DENYLIST` always wins: any
    configured host that is exactly a denylisted host, or a subdomain of one (e.g.
    `jobs.linkedin.com`), is subtracted from the result even if explicitly configured — the
    denylist cannot be overridden by config (ADR-0005 §3).
    """
    raw = os.environ.get(RENDER_ALLOWLIST_ENV)
    if raw is None and env_path is not None:
        raw = _parse_env_file(Path(env_path)).get(RENDER_ALLOWLIST_ENV)
    if raw is None or not raw.strip():
        hosts = set(DEFAULT_RENDER_ALLOWLIST)
    else:
        hosts = {part.strip().lower() for part in raw.split(",") if part.strip()}
    return frozenset(host for host in hosts if not _is_denylisted_host(host))
