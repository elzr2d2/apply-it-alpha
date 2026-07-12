#!/usr/bin/env python3
"""Deprecated shim: the canonical release verdict is scripts/check_release.py.

This entry point used to run only pytest + the oracle, which could report the
project green while skipping every webapp check. It now delegates to the full
release runner so no documented command can under-report.

    py tests/run_all.py        # same as: py scripts/check_release.py
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "check_release", Path(__file__).resolve().parent.parent / "scripts" / "check_release.py")
_check_release = importlib.util.module_from_spec(_spec)
sys.modules["check_release"] = _check_release
_spec.loader.exec_module(_check_release)

if __name__ == "__main__":
    print("run_all.py is deprecated - delegating to scripts/check_release.py", flush=True)
    sys.exit(_check_release.main(sys.argv[1:]))
