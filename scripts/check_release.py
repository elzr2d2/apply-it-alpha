#!/usr/bin/env python3
"""Canonical release check: one command answers whether the project is releasable.

Runs every release check in order, collects all results (a failure never skips
later checks), prints a compact summary naming each failed check, and exits
nonzero when any required check fails.

    py scripts/check_release.py            # full run
    py scripts/check_release.py --strict   # also fail on skipped optional checks
    py scripts/check_release.py --list     # print the check list and exit

The webapp checks (backend tests, frontend tests, frontend build, npm audit)
are required: a missing npm is a FAIL, never a silent skip. pip-audit is
optional until it ships in the dev extras; without --strict a missing
pip-audit reports SKIP.
"""
from __future__ import annotations

import argparse
import importlib.util
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

PASS = "PASS"
FAIL = "FAIL"
SKIP = "SKIP"


@dataclass
class Check:
    name: str
    cmd: list[str] | None  # None => skipped, skip_reason says why
    skip_reason: str = ""
    cwd: Path | None = None


@dataclass
class Result:
    name: str
    status: str
    exit_code: int | None = None
    detail: str = ""


def _npm() -> str | None:
    return shutil.which("npm")


def _has_pip_audit() -> bool:
    return importlib.util.find_spec("pip_audit") is not None


def build_checks(npm: str | None = None, pip_audit_available: bool | None = None) -> list[Check]:
    """The release check list, in contract order (see docs/plans alpha plan, Task 1.2)."""
    if npm is None:
        npm = _npm()
    if pip_audit_available is None:
        pip_audit_available = _has_pip_audit()

    py = sys.executable
    npm_missing = "npm not found on PATH — web checks are required and cannot be skipped"

    def npm_cmd(*args: str) -> list[str] | None:
        return [npm, *args] if npm else None

    checks = [
        Check("pytest-root", [py, "-m", "pytest", "-q"]),
        Check("pytest-backend", [py, "-m", "pytest", "webapp/backend/tests", "-q"]),
        Check("frontend-tests", npm_cmd("--prefix", "webapp/frontend", "run", "test:run"),
              skip_reason=npm_missing),
        Check("frontend-build", npm_cmd("--prefix", "webapp/frontend", "run", "build"),
              skip_reason=npm_missing),
        Check("oracle", [py, str(REPO / "tests" / "oracle" / "run_oracle.py")]),
        Check("pip-audit",
              [py, "-m", "pip_audit"] if pip_audit_available else None,
              skip_reason="pip-audit not installed (py -m pip install pip-audit)"),
        Check("npm-audit", npm_cmd("--prefix", "webapp/frontend", "audit", "--omit=dev"),
              skip_reason=npm_missing),
        # Migration and integrity fixture checks land here in later phases.
    ]
    return checks


# Checks that may SKIP without failing the run (unless --strict).
OPTIONAL = frozenset({"pip-audit"})


def run_check(check: Check, run=subprocess.run) -> Result:
    if check.cmd is None:
        if check.name in OPTIONAL:
            return Result(check.name, SKIP, detail=check.skip_reason)
        return Result(check.name, FAIL, detail=check.skip_reason)

    print(f"\n=== {check.name}: {' '.join(check.cmd)}", flush=True)
    started = time.monotonic()
    try:
        completed = run(check.cmd, cwd=check.cwd or REPO)
        code = completed.returncode
    except OSError as exc:
        return Result(check.name, FAIL, detail=f"could not start: {exc}")
    duration = time.monotonic() - started
    status = PASS if code == 0 else FAIL
    return Result(check.name, status, exit_code=code,
                  detail=f"{duration:.0f}s" if status == PASS else f"exit {code}")


def summarize(results: list[Result], strict: bool) -> int:
    print(f"\n{'=' * 60}\nRELEASE CHECK SUMMARY\n{'=' * 60}")
    for r in results:
        line = f"  {r.status}: {r.name}"
        if r.detail:
            line += f" ({r.detail})"
        print(line)

    failed = [r.name for r in results if r.status == FAIL]
    skipped = [r.name for r in results if r.status == SKIP]
    if strict:
        failed += skipped
        skipped = []

    if failed:
        print(f"\nRELEASE CHECK: FAIL — failed checks: {', '.join(failed)}")
        return 1
    if skipped:
        print(f"\nRELEASE CHECK: PASS (skipped optional: {', '.join(skipped)})")
    else:
        print("\nRELEASE CHECK: PASS")
    return 0


def main(argv: list[str] | None = None, run=subprocess.run) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--strict", action="store_true",
                        help="treat skipped optional checks as failures")
    parser.add_argument("--list", action="store_true", help="print the check list and exit")
    args = parser.parse_args(argv)

    checks = build_checks()
    if args.list:
        for check in checks:
            print(check.name)
        return 0

    results = [run_check(check, run=run) for check in checks]
    return summarize(results, strict=args.strict)


if __name__ == "__main__":
    sys.exit(main())
