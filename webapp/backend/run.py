#!/usr/bin/env python3
"""Entrypoint: `py webapp/backend/run.py [--port N] [--live | --api] [--demo | --real]`.

Loopback only by construction. Default data root is `webapp/data/` (gitignored, auto-created
empty on first boot — zero-config, no PII). Pass --demo to use the PII-free `demo/` sample pack
instead (equivalent to `APPLYIT_DATA_ROOT=demo`); --real points at the repo root itself, i.e.
the REAL `profile/` + `data/jobs.json` + `jobs/` tree (equivalent to `APPLYIT_DATA_ROOT=.`;
personal data — the flag is the human sign-off CLAUDE.md requires, and the dev.py launcher
additionally asks for interactive confirmation). Either flag wins over any ambient
APPLYIT_DATA_ROOT already set in the environment. Use --live to switch the pipeline to the real
Claude Code CLI runner (costed); --api selects Anthropic-API mode (A4: a real, costed Anthropic
SDK call per generation stage). Default (neither flag) is the deterministic mock, or
APPLYIT_AI_MODE if set.
"""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="apply-it local web app backend")
    ap.add_argument("--host", default=None)
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--live", action="store_true",
                    help="real subprocess-backed pipeline via Claude Code CLI (costed); "
                         "default is the mock")
    ap.add_argument("--api", action="store_true",
                    help="Anthropic-API mode seam (A4 wires the real, costed call); "
                         "default is the mock")
    ap.add_argument("--demo", action="store_true",
                    help="use the PII-free demo/ sample data root instead of webapp/data/ "
                         "(wins over any ambient APPLYIT_DATA_ROOT)")
    ap.add_argument("--real", action="store_true",
                    help="use the repo's REAL profile//data//jobs/ tree as the data root "
                         "(personal data; wins over any ambient APPLYIT_DATA_ROOT)")
    args = ap.parse_args()
    if args.live and args.api:
        ap.error("--live and --api are mutually exclusive")
    if args.demo and args.real:
        ap.error("--demo and --real are mutually exclusive")
    if args.demo:
        os.environ["APPLYIT_DATA_ROOT"] = "demo"
    if args.real:
        os.environ["APPLYIT_DATA_ROOT"] = "."

    from app import config  # noqa: E402
    from app.main import run  # noqa: E402

    run(host=args.host or config.HOST, port=args.port or config.PORT,
        live=args.live, api=args.api)
