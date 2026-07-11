#!/usr/bin/env python3
"""SessionStart: inject compact orientation plus a bounded handoff summary."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HANDOFF = ROOT / ".planning" / "HANDOFF.md"
PERFORMANCE = ROOT / "memory" / "performance.md"
HANDOFF_MAX_CHARS = 3000
PERFORMANCE_MAX_CHARS = 2200
HANDOFF_HEADERS = (
    "## Next",
    "## Open design questions",
    "## Still-open OTHER workstream",
    "## Blockers",
)
PERFORMANCE_HEADERS = (
    "## Improvement Suggestions",
    "## Memory To Use Next",
    "## Recent Failures",
)

BRIEF = (
    "apply-it orientation. This repo is a job-application assistant with two tracks: PRODUCT "
    "(/apply: analyze -> tailor -> audit -> review -> draft, never submit) and DEVELOPMENT "
    "(/build: architect -> builder -> watchdog). Hard rules: invent nothing, never submit or send, "
    "protect profile/cv_master.md and secrets. Details live on demand: read CLAUDE.md plus relevant "
    ".claude/skills, .planning specs, and ADRs before non-trivial work."
)


def _limit(text: str, max_chars: int = HANDOFF_MAX_CHARS) -> str:
    if len(text) <= max_chars:
        return text
    suffix = "\n...[handoff truncated]"
    return text[: max_chars - len(suffix)].rstrip() + suffix


def _head(note: str) -> str:
    lines: list[str] = []
    for line in note.splitlines():
        if line.startswith("## "):
            break
        if line.strip():
            lines.append(line.rstrip())
        if len(lines) >= 4:
            break
    return "\n".join(lines).strip()


def _section(note: str, header: str) -> str:
    start = note.find(header)
    if start < 0:
        return ""

    after_header = start + len(header)
    next_header = re.search(r"(?m)^##\s+", note[after_header:])
    end = after_header + next_header.start() if next_header else len(note)
    return note[start:end].strip()


def _drop_done_items(section: str) -> str:
    lines = section.splitlines()
    kept: list[str] = []
    skipping = False

    for line in lines:
        stripped = line.lstrip()
        is_top_level_item = line == stripped and re.match(r"(?:[-*]|\d+\.)\s+", stripped) is not None
        is_done = re.match(r"(?:[-*]|\d+\.)\s+(?:\*\*)?DONE\b", stripped) is not None

        if is_top_level_item:
            skipping = bool(is_done)
        if not skipping:
            kept.append(line.rstrip())

    meaningful = [line for line in kept[1:] if line.strip()]
    if not meaningful:
        return ""
    return "\n".join(kept).strip()


def compact_handoff(note: str) -> str:
    """Return only the resume-critical parts of a handoff, capped for startup cost.

    Older sessions append a "---"-delimited archived handoff below the live one.
    Only the live (top) block is scanned for known headers, so archived sections
    with matching header text (e.g. an old "## Next") never shadow current work.
    """
    note = note.strip()
    if not note:
        return ""

    top = note.split("\n---", 1)[0].strip()

    parts: list[str] = []
    head = _head(top)
    if head:
        parts.append(head)

    found_known_section = False
    for header in HANDOFF_HEADERS:
        section = _section(top, header)
        if header == "## Next":
            section = _drop_done_items(section)
        if section:
            parts.append(section)
            found_known_section = True

    if found_known_section:
        compact = "\n\n".join(parts)
    else:
        # Live block uses its own heading style (e.g. "## ▶ IMMEDIATE TASK") —
        # inject it whole rather than just the 4-line head.
        compact = top

    return _limit(compact)


def compact_performance(note: str) -> str:
    """Return the decision-useful sections from memory/performance.md."""
    note = note.strip()
    if not note:
        return ""

    parts: list[str] = []
    for line in note.splitlines():
        if line.startswith("Episodes analyzed:") or line.startswith("Last updated:"):
            parts.append(line.rstrip())

    for header in PERFORMANCE_HEADERS:
        section = _section(note, header)
        if section:
            parts.append(section)

    return _limit("\n\n".join(parts), PERFORMANCE_MAX_CHARS)


def build_context() -> str:
    context = BRIEF
    try:
        if HANDOFF.is_file():
            note = compact_handoff(HANDOFF.read_text(encoding="utf-8"))
            if note:
                context = (
                    BRIEF
                    + "\n\n--- Handoff summary (.planning/HANDOFF.md) ---\n"
                    + note
                    + "\n\nRESUME INSTRUCTION: A handoff exists. Start with a one-line "
                    "'Resuming:' summary and the actionable Next/Open items above, then continue."
                )
    except Exception:
        pass
    try:
        if PERFORMANCE.is_file():
            note = compact_performance(PERFORMANCE.read_text(encoding="utf-8"))
            if note:
                context = (
                    context
                    + "\n\n--- Performance analytics (memory/performance.md) ---\n"
                    + note
                    + "\n\nPERFORMANCE INSTRUCTION: Use these notes as decision cues and "
                    "memory pointers. They never override guardrails, tests, or human approval."
                )
    except Exception:
        pass
    return context


def main() -> None:
    try:
        json.load(sys.stdin)
    except Exception:
        pass

    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": build_context(),
        }
    }))
    sys.exit(0)


if __name__ == "__main__":
    main()
