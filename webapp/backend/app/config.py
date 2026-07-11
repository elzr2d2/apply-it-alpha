"""Runtime configuration for the apply-it web app backend.

Data root defaults to `webapp/data/` (gitignored, auto-created empty on first boot by
`main._bootstrap_data_root`) so a fresh checkout works zero-config with no dependency on the
PII-free `demo/` sample pack. `demo/` is opt-in only (`--demo` flag / `APPLYIT_DATA_ROOT=demo`).
Override with APPLYIT_DATA_ROOT (relative to repo root, or absolute) to point at any conforming
root, including a real `profile/`/`data/` root (human sign-off required for that case).
"""
from __future__ import annotations

import os
from pathlib import Path

# config.py -> app -> backend -> webapp -> <repo root>
REPO_ROOT = Path(__file__).resolve().parents[3]

HOST = "127.0.0.1"
PORT = int(os.environ.get("APPLYIT_PORT", "8000"))

# Vite dev server origin allowed through CORS in dev. Prod build is served same-origin.
VITE_DEV_ORIGIN = os.environ.get("APPLYIT_VITE_ORIGIN", "http://localhost:5173")

# Built frontend (vite build output). Served same-origin when present.
FRONTEND_DIST = REPO_ROOT / "webapp" / "frontend" / "dist"


def data_root() -> Path:
    """Absolute path to the active data root (default: <repo>/webapp/data, auto-created empty on
    boot). Set APPLYIT_DATA_ROOT=demo (or pass --demo to run.py/dev.py) to use the PII-free
    sample pack instead."""
    raw = os.environ.get("APPLYIT_DATA_ROOT", "webapp/data")
    p = Path(raw)
    return p.resolve() if p.is_absolute() else (REPO_ROOT / p).resolve()


def db_path() -> Path:
    """SQLite file lives beside the data root so a demo run and a real run don't collide."""
    override = os.environ.get("APPLYIT_DB_PATH")
    if override:
        return Path(override).resolve()
    return data_root() / ".webapp" / "applyit.db"


def usage_log_path() -> Path:
    """Path to the API-usage-telemetry JSONL file (env override APPLYIT_USAGE_LOG else
    <repo>/memory/agent_usage.jsonl)."""
    override = os.environ.get("APPLYIT_USAGE_LOG")
    if override:
        return Path(override).resolve()
    return (REPO_ROOT / "memory" / "agent_usage.jsonl").resolve()


def jobs_json_path() -> Path:
    return data_root() / "data" / "jobs.json"


def jobs_dir() -> Path:
    return data_root() / "jobs"


def profile_dir() -> Path:
    return data_root() / "profile"


AI_MODES = {"mock", "api", "cli"}


def ai_mode() -> str:
    """Effective AI mode, read from APPLYIT_AI_MODE at call time (never cached).

    One of "mock" (default, deterministic, free), "api" (Anthropic SDK — wired in A4), or "cli"
    (shells the Claude Code CLI — the existing `--live` runner). Unknown values are a config
    error, not a silent fallback.
    """
    raw = os.environ.get("APPLYIT_AI_MODE", "mock").strip().lower()
    if raw not in AI_MODES:
        raise ValueError(f"Unknown APPLYIT_AI_MODE={raw!r}; expected one of {sorted(AI_MODES)}")
    return raw


def anthropic_model() -> str:
    """Anthropic model id for API-mode calls (APPLYIT_AI_MODEL, default claude-opus-4-8)."""
    return os.environ.get("APPLYIT_AI_MODEL", "claude-opus-4-8")


def anthropic_audit_model() -> str:
    """Model id for truth-audit classification calls (APPLYIT_AUDIT_MODEL).

    Defaults to `anthropic_model()` so audit behavior is unchanged until a human explicitly
    opts into a cheaper classifier. The audit emits one word (PASS/FAIL, max_tokens=8), so a
    mid-tier model is usually sufficient -- but that switch is a deliberate human decision.
    """
    return os.environ.get("APPLYIT_AUDIT_MODEL") or anthropic_model()


def anthropic_api_key() -> str | None:
    """The Anthropic API key from ANTHROPIC_API_KEY, or None if unset/empty.

    Callers must only ever use this as a presence check (bool) outside of the Anthropic SDK's
    own env auto-read — never log, persist, or echo the value.
    """
    key = os.environ.get("ANTHROPIC_API_KEY")
    return key if key else None
