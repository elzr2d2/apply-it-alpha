#!/usr/bin/env python3
"""Aggregate runner: execute all project done-signals and return a single exit code.

Runs in order:
  1. py -m pytest -q (pytest suite, testpaths=tests in pyproject.toml)
  2. py tests/oracle/run_oracle.py (positioning oracle — expected RED on coverage)
  
Collects exit codes, prints PASS/FAIL per check, and aggregates:
  - Exit 0 if ALL pass
  - Exit 1 if ANY fail

Note: the oracle is expected RED right now (coverage gate not yet met) — that's intentional.

    py tests/run_all.py
"""
from __future__ import annotations
import subprocess
import sys
from pathlib import Path

# Resolve repo root relative to this file's location
HERE = Path(__file__).resolve().parent
REPO = HERE.parent

def run_check(name: str, cmd: list[str] | str, cwd: Path | None = None) -> tuple[str, int]:
    """Run a single check, return (name, exit_code)."""
    if cwd is None:
        cwd = REPO
    
    print(f"\n{'='*60}")
    print(f"Running: {name}")
    print(f"{'='*60}")
    
    try:
        if isinstance(cmd, str):
            # Direct script: use 'py' launcher
            result = subprocess.run(cmd, shell=True, cwd=cwd)
        else:
            # Module or list of args
            result = subprocess.run(cmd, cwd=cwd)
        exit_code = result.returncode
    except Exception as e:
        print(f"ERROR running {name}: {e}")
        exit_code = 1
    
    status = "PASS" if exit_code == 0 else "FAIL"
    print(f"{name}: {status} (exit {exit_code})")
    return name, exit_code

def main() -> int:
    checks = [
        ("pytest", [sys.executable, "-m", "pytest", "-q"]),
        ("oracle", "py tests/oracle/run_oracle.py"),
    ]
    
    results: list[tuple[str, int]] = []
    for name, cmd in checks:
        name, code = run_check(name, cmd, cwd=REPO)
        results.append((name, code))
    
    # Summary
    print(f"\n{'='*60}")
    print("SUMMARY")
    print(f"{'='*60}")
    passed = sum(1 for _, code in results if code == 0)
    total = len(results)
    
    for name, code in results:
        status = "PASS" if code == 0 else "FAIL"
        print(f"  {status}: {name}")
    
    print(f"\nrun_all: {passed}/{total} green")
    
    all_passed = all(code == 0 for _, code in results)
    return 0 if all_passed else 1

if __name__ == "__main__":
    sys.exit(main())
