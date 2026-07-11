#!/usr/bin/env python3
"""Thin CLI wrapper around `sources.liveness.verify_lead` (ADR-0005 slice 3).

Wiring only: connect+migrate the sqlite store, resolve the render allowlist/cap from
`sources.config`, call `verify_lead`, and print the resulting `LivenessResult` as JSON to
stdout. No verdict logic lives here — that stays in `sources/liveness.py`.

Usage:
    py scripts/verify_lead.py <url> [--db path/to/sources.db]

Exits 0 with `{"verdict", "reason", "url", "title", "text"}` JSON on stdout. A missing/bad
`url` argument exits non-zero via argparse's own error handling.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from sources import config, liveness, store  # noqa: E402

DEFAULT_DB_PATH = ROOT / "data" / "sources.db"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify a single lead URL is a real, currently open posting via "
        "headless render (ADR-0005) and print the result as JSON."
    )
    parser.add_argument("url", help="the lead URL to verify")
    parser.add_argument(
        "--db",
        default=str(DEFAULT_DB_PATH),
        help="path to the sources sqlite db (default: data/sources.db under the repo root)",
    )
    args = parser.parse_args(argv)

    conn = store.connect(args.db)
    store.migrate(conn)

    env_path = ROOT / ".env"
    allowlist = config.ats_render_allowlist(env_path)
    cap = config.render_daily_cap(env_path)

    result = liveness.verify_lead(args.url, conn=conn, allowlist=allowlist, cap=cap)
    print(json.dumps(dataclasses.asdict(result)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
