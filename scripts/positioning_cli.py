#!/usr/bin/env python3
"""Deterministic CLI wrapper around `positioning.select_positioning_mode` (SPEC §7 step 5).

Thin wiring seam: reads a JD file, calls the locked scorer, and prints its result as JSON
to stdout. No AI calls, no guessing — the mode always comes from the scorer, never from an
agent reading the JD by eye.

Usage:
    py scripts/positioning_cli.py --jd <path/to/jd.txt>
    py scripts/positioning_cli.py --id <job-id>   # resolves jobs/<job-id>/jd.txt

Exits 0 with `{"mode", "confidence", "runner_up", "why"}` JSON on stdout on success.
Exits non-zero with an error message on stderr on missing file / bad args.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from positioning import select_positioning_mode  # noqa: E402


def _resolve_jd_path(args: argparse.Namespace) -> Path:
    if args.jd:
        return Path(args.jd)
    return ROOT / "jobs" / args.id / "jd.txt"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Print the deterministic positioning-mode selection for a JD as JSON."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--jd", help="path to a jd.txt file")
    group.add_argument("--id", help="job id; resolves jobs/<id>/jd.txt")
    args = parser.parse_args(argv)

    jd_path = _resolve_jd_path(args)
    if not jd_path.exists():
        print(f"error: JD file not found: {jd_path}", file=sys.stderr)
        return 1

    jd_text = jd_path.read_text(encoding="utf-8")
    result = select_positioning_mode(jd_text)
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
