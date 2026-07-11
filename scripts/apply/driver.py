"""Truthfulness core of the Greenhouse apply driver (ADR-0007 slice S2).

This module holds the two enforcement points ADR-0007 §2/§3 authorize:

- `validate_answers` never invents a value. Every proposed form answer in a human-owned
  `jobs/<id>/apply_answers.json` must carry a `source` that is either the literal `"human"`
  (identity fields sourced from `profile/preferences.yaml` by convention) or a path to a file
  that actually exists. A value the human hasn't traced to a real file cannot pass — a dangling
  source path, or a mapped field with no value, is a hard `AnswersError`, never silently dropped
  or padded.
- `unmapped_required` computes which of the form's `required` fields have no non-empty mapping.
  It never fills the gap; it only reports it, so the driver (a later slice) can hard-stop rather
  than guess or submit an incomplete/fabricated answer set.

Pure logic only: both functions only ever *read* the filesystem to check existence. Neither
writes a file, launches a browser, or touches the network.

`require_greenhouse_host` (ADR-0007 slice S3) is likewise pure: it only parses a URL's host and
checks it against the existing denylist/allowlist machinery in `sources.liveness`/`sources.config`
— no browser is built and no network call happens before (or as part of) this check.

Slice S4 adds the form-filling engine: `run_apply` drives a rendered Greenhouse form through an
injectable browser seam (`Page`/`Browser` protocols), mirroring `sources.liveness`'s `render=`
seam and lazy-Playwright-import style exactly. With `submit=False` (the whole of S4's reachable
scope) the driver fills every mapped field, attaches uploads, screenshots the completed pre-submit
form, and stops — `.click(...)` is never invoked on that path.

Slice S5 wires `submit=True`: a fresh in-code approval re-check (`check_fresh_approval`, mirroring
`.claude/hooks/no_autosubmit.py`'s `load_active_approvals` fail-closed semantics exactly, without
importing into the hook), a persistent double-apply guard (`already_submitted`/`SUBMITTED.json`),
and — only past every gate — exactly one `.click(...)` on the rendered form, followed by writing
`SUBMITTED.json` and auto-revoking `APPROVED_FOR_SUBMIT.json` (ADR-0007 §4/§5/§6).
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol
from urllib.parse import urlsplit

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from sources import config, liveness  # noqa: E402
import approve_submit  # noqa: E402 — reuse APPROVAL_FILENAME; no TTL logic imported

_UPLOAD_ROLES = ("resume", "cover_letter")


class AnswersError(Exception):
    """Raised when `apply_answers.json` fails truthfulness validation (ADR-0007 §2/§3):
    a field's source cannot be traced to an existing file, a mapped field has no value, or a
    named upload path does not exist."""


class HostError(Exception):
    """Raised by `require_greenhouse_host` (ADR-0007 §1) when a URL's host is either
    permanently denylisted or not a recognized Greenhouse ATS host. No browser is built before
    this check runs, and none is built if it raises."""


@dataclass
class AnswersPlan:
    """Resolved, validated answers ready for the (later) form-filling slice.

    `fields` maps a Greenhouse field key to its validated value. `uploads` maps an upload role
    ("resume", "cover_letter") to its resolved, existing `Path` — only roles actually present in
    the input `answers` dict appear here.
    """

    fields: dict[str, str] = field(default_factory=dict)
    uploads: dict[str, Path] = field(default_factory=dict)


def _resolve_source(source: str, *, job_dir: Path, profile_root: Path) -> Path:
    """Resolve a non-"human" `source` string to a filesystem path.

    Convention: a `profile/...` path resolves relative to `profile_root.parent` (i.e. the repo
    root — so `profile/preferences.yaml` resolves to `profile_root.parent / "profile" /
    "preferences.yaml"`, equivalently `profile_root / "preferences.yaml"`). Any other (bare
    filename or relative path) source resolves under `job_dir`.
    """
    if source.startswith("profile/"):
        return profile_root.parent / source
    return job_dir / source


def validate_answers(answers: dict, job_dir: Path, *, profile_root: Path) -> AnswersPlan:
    """Validate a human-owned `apply_answers.json` dict against the truthfulness law (ADR-0007
    §2). PURE — only reads the filesystem to check existence; never writes anything.

    Rules enforced (each violation raises `AnswersError`):
    - Every field's `source` must be the literal `"human"` or resolve to an existing file.
    - Every mapped field must carry a non-empty `value` — a blank value is not a valid answer.
    - `resume`/`cover_letter`, if present in `answers`, must resolve under `job_dir` and exist;
      a missing upload key is allowed (not every form needs one), but a present-but-nonexistent
      path is a hard error.

    Returns the resolved `AnswersPlan` on success.
    """
    fields: dict[str, str] = {}
    for key, spec in answers.get("fields", {}).items():
        value = spec.get("value", "")
        source = spec.get("source", "")

        if not value:
            raise AnswersError(f"field '{key}': empty value is not a valid answer")

        if source != "human":
            resolved = _resolve_source(source, job_dir=job_dir, profile_root=profile_root)
            if not resolved.exists():
                raise AnswersError(f"field '{key}': source '{source}' does not exist")

        fields[key] = value

    uploads: dict[str, Path] = {}
    for role in _UPLOAD_ROLES:
        rel = answers.get(role)
        if rel is None:
            continue
        resolved = job_dir / rel
        if not resolved.exists():
            raise AnswersError(f"upload '{role}': path '{rel}' does not exist")
        uploads[role] = resolved

    return AnswersPlan(fields=fields, uploads=uploads)


def unmapped_required(required_fields: list[str], answers: dict) -> list[str]:
    """Return the sorted list of `required_fields` with no non-empty mapping in
    `answers["fields"]` (ADR-0007 §3). PURE — no filesystem access at all.

    An empty return means every required field is covered. A field mapped with an empty value
    counts as unmapped — the driver never treats a blank as a valid answer. This function only
    computes the gap; a later slice hard-stops the driver when the result is non-empty rather
    than padding, guessing, or synthesizing a value to fill it.
    """
    mapped = answers.get("fields", {})
    missing = [
        key
        for key in required_fields
        if not mapped.get(key, {}).get("value", "")
    ]
    return sorted(missing)


def require_greenhouse_host(url: str) -> None:
    """Refuse any non-Greenhouse or denylisted host BEFORE any browser is built (ADR-0007 §1).

    Reuses the exact-or-subdomain host matcher and host sets already established by the
    liveness lane: `sources.liveness._host_matches`, `sources.liveness._GREENHOUSE_HOSTS`, and
    `sources.config.RENDER_DENYLIST`. No new host is added to any list here.

    Gating order mirrors `liveness.verify_lead`: the denylist is checked FIRST, so a
    denylisted-and-also-non-Greenhouse host (there is no overlap today, but the order is
    load-bearing) always raises the "permanently excluded" message, never "not a Greenhouse ATS
    host". Returns `None` on a recognized Greenhouse host; raises `HostError` otherwise.
    """
    host = (urlsplit(url).hostname or "").lower()

    if liveness._host_matches(host, config.RENDER_DENYLIST):
        raise HostError(f"host '{host}' permanently excluded")

    if not liveness._host_matches(host, liveness._GREENHOUSE_HOSTS):
        raise HostError(f"host '{host}' not a Greenhouse ATS host")


# --- S4: form-filling engine ---------------------------------------------------------------


class PlaywrightUnavailable(Exception):
    """Raised when the `playwright` package (the `render` optional extra) is not installed.
    Mirrors `sources.liveness.PlaywrightUnavailable` exactly — a separate class because this
    lane (ADR-0007) is a distinct browser session/counter from the liveness lane (ADR-0005)."""


class Page(Protocol):
    """The minimal seam `run_apply` needs from a rendered Greenhouse form page. The real
    implementation is a thin Playwright wrapper; tests inject a `FakePage`. Named to match
    Playwright's own API where reasonable so the real adapter stays a thin pass-through."""

    def goto(self, url: str) -> None: ...

    def required_field_keys(self) -> list[str]:
        """Keys of the fields the rendered Greenhouse form marks REQUIRED."""
        ...

    def fill(self, key: str, value: str) -> None: ...

    def set_input_files(self, role: str, path: Path) -> None: ...

    def screenshot(self, path: Path) -> None: ...

    def click(self, selector: str) -> None:
        """Only ever called by the (S5) submit path. S4 never reaches this."""
        ...


class Browser(Protocol):
    """Seam that produces a `Page`. The real implementation launches (and later closes) a
    headless Playwright browser; tests inject a `FakeBrowser`."""

    def new_page(self) -> Page: ...


APPROVAL_FILENAME = approve_submit.APPROVAL_FILENAME
SUBMITTED_FILENAME = "SUBMITTED.json"


def check_fresh_approval(job_dir: Path, url: str, *, now: datetime) -> tuple[bool, str]:
    """In-code re-check of `jobs/<id>/APPROVED_FOR_SUBMIT.json` (ADR-0007 §4, defense #2).

    Mirrors `.claude/hooks/no_autosubmit.py`'s `load_active_approvals` fail-closed semantics
    exactly (same read, same normalization, same comparison) without importing into the hook —
    the hook runs as its own `py` subprocess and must not gain a new import dependency. `now` is
    injected so tests never depend on the wall clock.

    Returns `(True, "fresh approval")` only when the marker exists, has a parseable `expires_at`
    that is still in the future relative to `now`, and (if the marker carries a non-empty `url`)
    that url matches the one being submitted. Every failure mode returns `(False, <reason>)`:
    - missing marker file,
    - missing/unparseable `expires_at` (fail-closed — same posture as the hook),
    - expired (`now >= expires_at`),
    - url mismatch (marker's `url` is non-empty and differs from the given `url`; an empty
      marker `url` is leniently allowed, matching the hook's `matching_approval`, which only
      ever positively matches on a non-empty job id or url and never rejects on emptiness).

    A naive (tz-less) `expires_at` is normalized to UTC before comparing (legacy-writer
    tolerance), identical to the hook.
    """
    marker_path = job_dir / APPROVAL_FILENAME
    if not marker_path.exists():
        return False, "no approval marker"

    try:
        doc = json.loads(marker_path.read_text(encoding="utf-8"))
        expires_at = datetime.fromisoformat(str(doc["expires_at"]))
    except Exception:
        return False, "approval missing/invalid expires_at"

    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if now >= expires_at:
        return False, "approval expired"

    marker_url = str(doc.get("url", ""))
    if marker_url and marker_url != url:
        return False, "approval url mismatch"

    return True, "fresh approval"


def already_submitted(job_dir: Path) -> bool:
    """True iff `job_dir / SUBMITTED.json` exists — the persistent double-apply guard
    (ADR-0007 §6). A `SUBMITTED.json` refuses re-submission of the same job regardless of any
    later, unrelated re-approval, unless the caller explicitly passes `force=True`."""
    return (job_dir / SUBMITTED_FILENAME).exists()


def _build_browser() -> Browser:
    """Real browser builder (the seam `run_apply` calls by default). Lazy Playwright import —
    mirrors `sources.liveness._render_page` exactly: importing this module must never require
    Playwright, and no browser/network activity happens at import time.

    Tests must NEVER call the real implementation below; every test injects a `browser=` fake
    and a sentinel test asserts this function itself is never invoked on the happy path.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise PlaywrightUnavailable(
            "Playwright is not installed. Install it with "
            '`py -m pip install -e ".[render]"` then `py -m playwright install chromium`.'
        ) from exc

    playwright = sync_playwright().start()
    browser = playwright.chromium.launch(headless=True)
    return browser  # pragma: no cover — real adapter, exercised only outside the test suite


@dataclass
class ApplyResult:
    """Outcome of `run_apply`.

    `stopped_reason` always explains why the driver stopped (review-gate, unmapped fields, or —
    in a later slice — post-submit). `screenshot` is set only once a screenshot was actually
    written (never on the unmapped-required early-exit, per ADR-0007 §3: no fill/screenshot when
    the form cannot be honestly completed).
    """

    filled: bool
    submitted: bool
    screenshot: Path | None
    unmapped: list[str]
    stopped_reason: str


_SUBMIT_SELECTOR = "#submit_app"


def run_apply(
    url: str,
    plan: AnswersPlan,
    *,
    submit: bool = False,
    screenshot_dir: Path,
    label: str = "review",
    browser: Browser | None = None,
    job_dir: Path | None = None,
    now: datetime | None = None,
    force: bool = False,
) -> ApplyResult:
    """Drive a Greenhouse application form from a validated `AnswersPlan` (ADR-0007 §5/§6).

    Load-bearing order:
    1. `require_greenhouse_host(url)` — raises `HostError` before any browser is built or used.
    2. `submit=True` ONLY: enforce, BEFORE any browser is built (fail fast, no wasted render):
       a. `job_dir` and `now` are required (raise `ValueError` if either is `None` — the CLI
          always supplies both).
       b. `already_submitted(job_dir)` and not `force` -> hard stop, no browser, no click.
       c. `check_fresh_approval(job_dir, url, now=now)` -> hard stop on any failure reason, no
          browser, no click. (Defense #2 — the `no_autosubmit.py` hook is defense #1.)
    3. Acquire a page via the injectable `browser` seam (defaults to the real `_build_browser`)
       and navigate to `url`.
    4. Read the form's required field keys and compute the unmapped gap (`unmapped_required`,
       ADR-0007 §3). Non-empty gap -> hard stop, NO fill, NO screenshot, `.click` never called
       (even with `submit=True` and a fresh approval — the truthfulness law still governs).
    5. Fill every field in `plan.fields` (and only those — never a value absent from the plan)
       and attach every upload in `plan.uploads`.
    6. Screenshot the completed pre-submit form to
       `screenshot_dir / f"apply_review_{label}.png"` — deterministic and injectable via `label`
       rather than a wall-clock timestamp, so tests stay reproducible.
    7. `submit=False`: return here. `.click(...)` is NEVER called on this path.
    8. `submit=True` (all gates above already passed): click the final Submit control EXACTLY
       ONCE. Only after the click returns successfully: write `jobs/<id>/SUBMITTED.json` and
       auto-revoke `APPROVED_FOR_SUBMIT.json` (ADR-0007 §6). If `.click` itself raises, neither
       write happens — but note a click that raises after partially submitting server-side is a
       real-world risk this in-process guard cannot observe; `SUBMITTED.json` reflects only
       whether the click call *returned*.
    """
    if submit:
        if job_dir is None or now is None:
            raise ValueError("submit=True requires both job_dir and now")
        if already_submitted(job_dir) and not force:
            return ApplyResult(
                filled=False,
                submitted=False,
                screenshot=None,
                unmapped=[],
                stopped_reason=(
                    "already submitted (SUBMITTED.json present); pass force to override"
                ),
            )
        approved, reason = check_fresh_approval(job_dir, url, now=now)
        if not approved:
            return ApplyResult(
                filled=False, submitted=False, screenshot=None, unmapped=[], stopped_reason=reason
            )

    require_greenhouse_host(url)

    browser_impl = browser if browser is not None else _build_browser()
    page = browser_impl.new_page()
    page.goto(url)

    required = page.required_field_keys()
    mapped_answers = {"fields": {key: {"value": value} for key, value in plan.fields.items()}}
    missing = unmapped_required(required, mapped_answers)
    if missing:
        return ApplyResult(
            filled=False,
            submitted=False,
            screenshot=None,
            unmapped=missing,
            stopped_reason=f"unmapped required fields: {', '.join(missing)}",
        )

    for key, value in plan.fields.items():
        page.fill(key, value)
    for role, path in plan.uploads.items():
        page.set_input_files(role, path)

    screenshot_path = screenshot_dir / f"apply_review_{label}.png"
    page.screenshot(screenshot_path)

    if not submit:
        return ApplyResult(
            filled=True,
            submitted=False,
            screenshot=screenshot_path,
            unmapped=[],
            stopped_reason="review-gate (no --submit)",
        )

    page.click(_SUBMIT_SELECTOR)

    submitted_marker = job_dir / SUBMITTED_FILENAME
    submitted_marker.write_text(
        json.dumps(
            {"job_id": job_dir.name, "url": url, "submitted_at": now.isoformat()}, indent=2
        )
        + "\n",
        encoding="utf-8",
    )
    approval_marker = job_dir / APPROVAL_FILENAME
    if approval_marker.exists():
        approval_marker.unlink()

    return ApplyResult(
        filled=True,
        submitted=True,
        screenshot=screenshot_path,
        unmapped=[],
        stopped_reason="submitted",
    )
