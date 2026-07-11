#!/usr/bin/env python3
"""Gated replace of profile/cv_master.md — the source of truth for every tailored CV.

This is the ONLY sanctioned way to replace the master CV outside of a human directly editing it
(which .claude/hooks/protect_master.py still gates with a per-edit approval prompt). Refuses to
write anything without --confirmed: that flag is the human's attestation that they reviewed the
new content start to finish, not a formality — mirrors scripts/approve_submit.py's style.

Validates the new content parses as a CV (render.parse_markdown: non-empty, has headings) before
touching anything on disk, backs up the existing master to
profile/cv_master.backup.<UTC-timestamp>.md, then writes the new master.

Usage:
    py scripts/set_master_cv.py <content-path> --confirmed [--note "..."]
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import render

ROOT = Path(__file__).resolve().parents[1]
MASTER_PATH_REL = "profile/cv_master.md"


def replace_master(content_path: Path, confirmed: bool, note: str = "") -> dict:
    """Validate `content_path` as a CV, back up the current master (if any), then replace it.

    Raises ValueError if not confirmed, or if the content fails to parse as a CV (see
    render.parse_markdown — empty input or no headings). Raises FileNotFoundError if
    content_path doesn't exist. Returns a result dict with repo-root-relative paths.
    """
    if not confirmed:
        raise ValueError(
            "refusing: pass confirmed=True (CLI: --confirmed) only after the human reviewed "
            "the new master CV content start to finish"
        )
    if not content_path.exists():
        raise FileNotFoundError(f"content not found: {content_path}")

    text = content_path.read_text(encoding="utf-8")
    render.parse_markdown(text)  # raises ValueError on empty / no-headings input

    master_path = ROOT / MASTER_PATH_REL
    backed_up = master_path.exists()
    backup_path = None
    if backed_up:
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup_path = master_path.with_name(f"cv_master.backup.{timestamp}.md")
        backup_path.write_text(master_path.read_text(encoding="utf-8"), encoding="utf-8")

    master_path.parent.mkdir(parents=True, exist_ok=True)
    master_path.write_text(text, encoding="utf-8")

    return {
        "master": str(master_path.relative_to(ROOT)),
        "backup": str(backup_path.relative_to(ROOT)) if backup_path else None,
        "note": note,
        "replaced_at": datetime.now(timezone.utc).isoformat(),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("content_path", type=Path, help="path to the new master CV markdown")
    ap.add_argument("--confirmed", action="store_true",
                    help="attest that the human reviewed the new content in full")
    ap.add_argument("--note", default="", help="optional context, e.g. what changed and why")
    args = ap.parse_args()

    try:
        result = replace_master(args.content_path, confirmed=args.confirmed, note=args.note)
    except (ValueError, FileNotFoundError) as exc:
        print(f"Refusing: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
