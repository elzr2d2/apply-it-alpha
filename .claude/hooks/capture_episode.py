#!/usr/bin/env python3
"""PostToolUse: append episode lines when writes touch tracked evaluator paths.

No AI, no network, and no file-content reads. The hook records path-level provenance only:
tracker writes, pipeline artifact writes, and ADR writes. It also understands Codex
apply_patch payloads, where the target path appears in patch metadata rather than file_path.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = os.getcwd()


def job_id_from_path(path: str) -> str | None:
    """Extract `<id>` from a `jobs/<id>/...` path. None otherwise."""
    parts = path.split("/")
    if len(parts) >= 3 and parts[0] == "jobs" and parts[1]:
        return parts[1]
    return None


def adr_slug(artifact: str) -> str:
    """`0003-signal-vocab-scope.md` -> `signal-vocab-scope`."""
    stem = artifact[:-3] if artifact.endswith(".md") else artifact
    lead, sep, rest = stem.partition("-")
    return rest if sep and lead.isdigit() else stem


def candidate_paths(payload: dict) -> list[str]:
    """Return normalized target paths from Write/Edit payloads or Codex apply_patch text."""
    tool_input = payload.get("tool_input") or {}
    raw_path = str(tool_input.get("file_path", "") or "").replace("\\", "/")
    if raw_path:
        return [raw_path]

    patch = str(tool_input.get("patch", "") or "")
    return [
        match.group(1).strip().replace("\\", "/")
        for match in re.finditer(r"(?m)^\*\*\* (?:Add|Update|Delete) File: (.+)$", patch)
    ]


def classify_path(path: str, ts: str = "") -> dict | None:
    """Classify one normalized path into a canonical episode dict, or None to skip.

    Recognized writes are observational: data/jobs.json or meta.json -> ops, analysis.md ->
    analyze, cv_tailored.md -> tailor, docs/adr/*.md -> decision. The write itself is not an
    evaluator verdict, so signal=tracker and pass=true.
    """
    if not path:
        return None
    if path.startswith("profile/") or "/profile/" in path:
        return None

    job_id = job_id_from_path(path)
    artifact = path.rsplit("/", 1)[-1]

    if path.endswith("data/jobs.json") or path.endswith("meta.json"):
        stage = "ops"
        run_id = job_id or ""
    elif artifact == "analysis.md" and job_id is not None:
        stage = "analyze"
        run_id = job_id
    elif artifact == "cv_tailored.md" and job_id is not None:
        stage = "tailor"
        run_id = job_id
    elif path.startswith("docs/adr/") and artifact.endswith(".md"):
        stage = "decision"
        run_id = adr_slug(artifact)
    else:
        return None

    return {
        "ts": ts,
        "stage": stage,
        "input_ref": path,
        "signal": "tracker",
        "pass": True,
        "detail": f"{artifact} written",
        "run_id": run_id,
    }


def classify_all(payload: dict, ts: str = "") -> list[dict]:
    """Pure classification of a PostToolUse payload into zero or more episode dicts."""
    episodes: list[dict] = []
    seen: set[str] = set()
    for path in candidate_paths(payload):
        if path in seen:
            continue
        seen.add(path)
        episode = classify_path(path, ts=ts)
        if episode is not None:
            episodes.append(episode)
    return episodes


def classify(payload: dict, ts: str = "") -> dict | None:
    """Backward-compatible first classification for tests and one-path callers."""
    episodes = classify_all(payload, ts=ts)
    return episodes[0] if episodes else None


def refresh_performance_notes() -> None:
    """Best-effort refresh of memory/performance.md after an episode append."""
    root = Path(ROOT)
    script = root / "scripts" / "performance_analytics.py"
    if not script.exists():
        return
    subprocess.run(
        [sys.executable, str(script), "--root", str(root), "--quiet"],
        cwd=root,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )


def main() -> None:
    try:
        payload = json.load(sys.stdin)
        episodes = classify_all(payload, ts=datetime.now(timezone.utc).isoformat())
        if episodes:
            target = os.path.join(ROOT, "memory", "episodes.jsonl")
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "a", encoding="utf-8") as f:
                for episode in episodes:
                    f.write(json.dumps(episode) + "\n")
            refresh_performance_notes()
    except Exception:
        pass
    sys.exit(0)


if __name__ == "__main__":
    main()
