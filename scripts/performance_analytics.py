#!/usr/bin/env python3
"""Deterministic agent-performance analytics from memory/episodes.jsonl.

No AI calls, no network, no profile/job-content reads. This script only reads the
episode log plus lesson metadata, then rewrites memory/performance.md as a compact
decision aid for future sessions.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class EpisodeRecord:
    ts: str
    stage: str
    signal: str
    passed: bool
    detail: str = ""
    input_ref: str = ""
    run_id: str = ""


@dataclass(frozen=True)
class LessonNote:
    lesson_id: str
    stage: str = ""
    status: str = ""
    importance: int = 0
    tags: tuple[str, ...] = ()


@dataclass(frozen=True)
class RecoveredRun:
    run_id: str
    stage: str
    signal: str
    failures_before_pass: int


@dataclass(frozen=True)
class PerformanceReport:
    total: int
    passes: int
    failures: int
    failures_by_stage: dict[str, int]
    failures_by_signal: dict[str, int]
    recent_failures: list[EpisodeRecord] = field(default_factory=list)
    recovered_runs: list[RecoveredRun] = field(default_factory=list)
    lessons_by_stage: dict[str, list[LessonNote]] = field(default_factory=dict)
    recent_decisions: list[EpisodeRecord] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)


def _as_bool(value: object, line_no: int) -> bool:
    if isinstance(value, bool):
        return value
    raise ValueError(f"episode line {line_no}: 'pass' must be a boolean")


def _episode_from_dict(raw: dict, line_no: int) -> EpisodeRecord:
    try:
        stage = str(raw["stage"])
        signal = str(raw["signal"])
        passed = _as_bool(raw["pass"], line_no)
    except KeyError as exc:
        raise ValueError(f"episode line {line_no}: missing {exc.args[0]!r}") from exc
    if not stage:
        raise ValueError(f"episode line {line_no}: stage is required")
    if not signal:
        raise ValueError(f"episode line {line_no}: signal is required")
    return EpisodeRecord(
        ts=str(raw.get("ts", "")),
        stage=stage,
        signal=signal,
        passed=passed,
        detail=str(raw.get("detail", "")),
        input_ref=str(raw.get("input_ref", "")),
        run_id=str(raw.get("run_id", "")),
    )


def load_episodes(path: Path) -> list[EpisodeRecord]:
    """Load the append-only episode log, failing loudly on malformed records."""
    if not path.exists():
        return []
    records: list[EpisodeRecord] = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"episode line {line_no}: malformed JSON") from exc
        if not isinstance(raw, dict):
            raise ValueError(f"episode line {line_no}: expected JSON object")
        records.append(_episode_from_dict(raw, line_no))
    return records


def _parse_list(value: str) -> tuple[str, ...]:
    value = value.strip()
    if not value.startswith("[") or not value.endswith("]"):
        return ()
    inner = value[1:-1].strip()
    if not inner:
        return ()
    return tuple(part.strip().strip("'\"") for part in inner.split(",") if part.strip())


def _strip_inline_comment(value: str) -> str:
    """Remove simple YAML inline comments used in memory/lessons.md metadata."""
    return value.split(" #", 1)[0].strip()


def _lesson_from_block(block: dict[str, str]) -> LessonNote | None:
    lesson_id = _strip_inline_comment(block.get("id", ""))
    if not lesson_id:
        return None
    importance_text = _strip_inline_comment(block.get("importance", "0"))
    try:
        importance = int(importance_text)
    except ValueError:
        importance = 0
    return LessonNote(
        lesson_id=lesson_id,
        stage=_strip_inline_comment(block.get("stage", "")),
        status=_strip_inline_comment(block.get("status", "")),
        importance=importance,
        tags=_parse_list(_strip_inline_comment(block.get("tags", ""))),
    )


def parse_lessons(path: Path) -> list[LessonNote]:
    """Read lightweight lesson metadata from fenced yaml blocks in memory/lessons.md."""
    if not path.exists():
        return []
    lessons: list[LessonNote] = []
    in_yaml = False
    block: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped == "```yaml":
            in_yaml = True
            block = {}
            continue
        if in_yaml and stripped == "```":
            lesson = _lesson_from_block(block)
            if lesson is not None:
                lessons.append(lesson)
            in_yaml = False
            block = {}
            continue
        if in_yaml and ":" in line:
            key, value = line.split(":", 1)
            block[key.strip()] = value.strip()
    return lessons


def _sort_recent(records: Iterable[EpisodeRecord]) -> list[EpisodeRecord]:
    return sorted(records, key=lambda record: record.ts, reverse=True)


def _lessons_by_stage(lessons: Iterable[LessonNote]) -> dict[str, list[LessonNote]]:
    result: dict[str, list[LessonNote]] = defaultdict(list)
    for lesson in lessons:
        if lesson.stage:
            result[lesson.stage].append(lesson)
    for stage, stage_lessons in result.items():
        result[stage] = sorted(
            stage_lessons,
            key=lambda lesson: (lesson.status != "promoted", -lesson.importance, lesson.lesson_id),
        )
    return dict(result)


def _recovered_runs(records: list[EpisodeRecord]) -> list[RecoveredRun]:
    grouped: dict[tuple[str, str, str], list[EpisodeRecord]] = defaultdict(list)
    for record in records:
        if record.run_id:
            grouped[(record.run_id, record.stage, record.signal)].append(record)

    recovered: list[RecoveredRun] = []
    for (run_id, stage, signal), group in grouped.items():
        ordered = sorted(group, key=lambda record: record.ts)
        failures_before_pass = 0
        for record in ordered:
            if record.passed:
                if failures_before_pass:
                    recovered.append(RecoveredRun(run_id, stage, signal, failures_before_pass))
                break
            failures_before_pass += 1
    return sorted(
        recovered,
        key=lambda item: (-item.failures_before_pass, item.stage, item.run_id, item.signal),
    )


def _lesson_ids(stage: str, lessons_by_stage: dict[str, list[LessonNote]]) -> str:
    ids = [lesson.lesson_id for lesson in lessons_by_stage.get(stage, [])[:2]]
    return ", ".join(ids)


def _build_suggestions(
    failures_by_stage: Counter,
    failures_by_signal: Counter,
    recovered: list[RecoveredRun],
    recent_decisions: list[EpisodeRecord],
    lessons_by_stage: dict[str, list[LessonNote]],
    total: int,
) -> list[str]:
    suggestions: list[str] = []

    tailor_lessons = _lesson_ids("tailor", lessons_by_stage)
    if failures_by_signal.get("truth-auditor", 0):
        lesson_clause = f" Consult memory lesson(s): {tailor_lessons}." if tailor_lessons else ""
        suggestions.append(
            "Before cv-tailor output is treated as final, run a literal claim-fidelity pass "
            "against the exact master-CV source lines." + lesson_clause
        )

    if failures_by_stage.get("discovery", 0):
        suggestions.append(
            "Before presenting job leads, live-verify each posting and silently drop dead or "
            "ambiguous leads."
        )

    if failures_by_signal.get("watchdog", 0):
        suggestions.append(
            "For the next build slice, state the done-signal first, run the narrowest local "
            "verification before watchdog, and avoid widening scope after the plan."
        )

    if recovered:
        worst = recovered[0]
        suggestions.append(
            f"Review recovered run {worst.run_id}: {worst.failures_before_pass} "
            f"{worst.stage}/{worst.signal} failure(s) happened before PASS. Start similar work "
            "from the last failure detail instead of re-discovering it."
        )

    if recent_decisions:
        newest = recent_decisions[0]
        suggestions.append(
            f"Before planning related work, read the latest human decision episode "
            f"({newest.run_id or newest.ts}) and preserve its rejected alternatives."
        )

    if not total:
        suggestions.append(
            "No episodes found yet. Start by logging watchdog, truth-auditor, oracle, and human "
            "decision verdicts with scripts/episodes.py."
        )

    if not suggestions:
        suggestions.append(
            "No active hot spot detected. Keep using bounded loops, explicit done-signals, and "
            "post-run episode logging."
        )

    return suggestions


def analyze(records: list[EpisodeRecord], lessons: list[LessonNote]) -> PerformanceReport:
    passes = sum(1 for record in records if record.passed)
    failures_list = [record for record in records if not record.passed]
    failures_by_stage = Counter(record.stage for record in failures_list)
    failures_by_signal = Counter(record.signal for record in failures_list)
    lessons_by_stage = _lessons_by_stage(lessons)
    recovered = _recovered_runs(records)
    recent_decisions = _sort_recent(
        record for record in records if record.stage == "decision" and record.signal == "human"
    )[:5]

    return PerformanceReport(
        total=len(records),
        passes=passes,
        failures=len(failures_list),
        failures_by_stage=dict(sorted(failures_by_stage.items())),
        failures_by_signal=dict(sorted(failures_by_signal.items())),
        recent_failures=_sort_recent(failures_list)[:5],
        recovered_runs=recovered[:5],
        lessons_by_stage=lessons_by_stage,
        recent_decisions=recent_decisions,
        suggestions=_build_suggestions(
            failures_by_stage,
            failures_by_signal,
            recovered,
            recent_decisions,
            lessons_by_stage,
            total=len(records),
        ),
    )


def _format_counts(counts: dict[str, int]) -> list[str]:
    if not counts:
        return ["- none"]
    return [f"- {key}: {value}" for key, value in sorted(counts.items(), key=lambda item: (-item[1], item[0]))]


def _short(text: str, limit: int = 180) -> str:
    clean = " ".join(text.split())
    if len(clean) <= limit:
        return clean
    return clean[: limit - 3].rstrip() + "..."


def render_markdown(report: PerformanceReport, generated_at: str | None = None) -> str:
    generated_at = generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = [
        "# Performance Analytics",
        "",
        "Generated from `memory/episodes.jsonl` and `memory/lessons.md`. This file is a "
        "decision aid for agents and the human; guardrails, deterministic tests, and human "
        "approval still win over any suggestion here.",
        "",
        f"Last updated: {generated_at}",
        f"Episodes analyzed: {report.total} ({report.passes} pass, {report.failures} fail)",
        "",
        "## Hot Spots",
        "",
        "Failures by stage:",
        *_format_counts(report.failures_by_stage),
        "",
        "Failures by signal:",
        *_format_counts(report.failures_by_signal),
        "",
        "## Improvement Suggestions",
        "",
    ]
    lines.extend(f"{index}. {suggestion}" for index, suggestion in enumerate(report.suggestions, start=1))

    lines.extend(["", "## Memory To Use Next", ""])
    if report.lessons_by_stage:
        for stage in sorted(report.lessons_by_stage):
            lesson_text = ", ".join(
                f"{lesson.lesson_id} ({lesson.status or 'unknown'}, importance {lesson.importance})"
                for lesson in report.lessons_by_stage[stage][:3]
            )
            lines.append(f"- {stage}: {lesson_text}")
    else:
        lines.append("- none")

    lines.extend(["", "## Recent Failures", ""])
    if report.recent_failures:
        for record in report.recent_failures:
            where = record.run_id or record.input_ref or "unknown-run"
            lines.append(
                f"- {record.ts} [{record.stage}/{record.signal}] {where}: {_short(record.detail)}"
            )
    else:
        lines.append("- none")

    lines.extend(["", "## Recovered Runs", ""])
    if report.recovered_runs:
        for item in report.recovered_runs:
            plural = "failure" if item.failures_before_pass == 1 else "failures"
            lines.append(
                f"- {item.run_id}: {item.stage}/{item.signal} recovered after "
                f"{item.failures_before_pass} {plural}"
            )
    else:
        lines.append("- none")

    lines.extend(["", "## Recent Human Decisions", ""])
    if report.recent_decisions:
        for record in report.recent_decisions:
            where = record.run_id or record.input_ref or "decision"
            lines.append(f"- {record.ts} {where}: {_short(record.detail)}")
    else:
        lines.append("- none")

    return "\n".join(lines).rstrip() + "\n"


def write_default_report(root: Path = ROOT, generated_at: str | None = None) -> Path:
    memory = root / "memory"
    report = analyze(
        load_episodes(memory / "episodes.jsonl"),
        parse_lessons(memory / "lessons.md"),
    )
    target = memory / "performance.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render_markdown(report, generated_at=generated_at), encoding="utf-8")
    return target


def _main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Update memory/performance.md from episodes and lessons."
    )
    parser.add_argument("--root", type=Path, default=ROOT, help="repo root (default: this repo)")
    parser.add_argument("--print", dest="print_report", action="store_true", help="print the report")
    parser.add_argument("--quiet", action="store_true", help="suppress the updated-path line")
    args = parser.parse_args(argv)

    target = write_default_report(args.root)
    if args.print_report:
        print(target.read_text(encoding="utf-8"), end="")
    elif not args.quiet:
        print(f"Updated {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
