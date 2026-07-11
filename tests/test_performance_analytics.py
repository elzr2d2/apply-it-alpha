from __future__ import annotations

import json

import performance_analytics


def _write_jsonl(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(json.dumps(record) for record in records) + "\n",
        encoding="utf-8",
    )


def test_load_episodes_rejects_malformed_json(tmp_path):
    path = tmp_path / "memory" / "episodes.jsonl"
    path.parent.mkdir()
    path.write_text("{not-json}\n", encoding="utf-8")

    try:
        performance_analytics.load_episodes(path)
    except ValueError as exc:
        assert "line 1" in str(exc)
    else:
        raise AssertionError("malformed JSONL should fail loudly")


def test_analyze_counts_failures_and_recovered_runs(tmp_path):
    episodes = tmp_path / "memory" / "episodes.jsonl"
    _write_jsonl(
        episodes,
        [
            {
                "ts": "2026-07-02T09:00:00Z",
                "stage": "tailor",
                "signal": "truth-auditor",
                "pass": False,
                "detail": "Unsupported title broadening",
                "input_ref": "jobs/a/cv.md",
                "run_id": "job-a",
            },
            {
                "ts": "2026-07-02T09:10:00Z",
                "stage": "tailor",
                "signal": "truth-auditor",
                "pass": True,
                "detail": "PASS after literal claim cleanup",
                "input_ref": "jobs/a/cv.md",
                "run_id": "job-a",
            },
            {
                "ts": "2026-07-02T10:00:00Z",
                "stage": "discovery",
                "signal": "human",
                "pass": False,
                "detail": "Dead posting was presented",
                "input_ref": ".claude/skills/dorking/SKILL.md",
                "run_id": "lead-check",
            },
        ],
    )
    lessons = [
        performance_analytics.LessonNote(
            lesson_id="claim-fidelity",
            stage="tailor",
            status="promoted",
            importance=9,
            tags=("truthfulness",),
        )
    ]

    report = performance_analytics.analyze(performance_analytics.load_episodes(episodes), lessons)

    assert report.total == 3
    assert report.failures == 2
    assert report.failures_by_stage["tailor"] == 1
    assert report.failures_by_stage["discovery"] == 1
    assert report.recovered_runs[0].run_id == "job-a"
    assert report.recovered_runs[0].failures_before_pass == 1
    assert any("claim-fidelity" in suggestion for suggestion in report.suggestions)
    assert any("live-verify" in suggestion for suggestion in report.suggestions)


def test_parse_lessons_reads_yaml_blocks(tmp_path):
    path = tmp_path / "memory" / "lessons.md"
    path.parent.mkdir()
    path.write_text(
        """# Lessons

```yaml
id: claim-fidelity
stage: tailor
status: promoted              # proposed | verified | promoted | retired
importance: 9                 # 1-10
tags: [truthfulness, cv-tailor]
```
""",
        encoding="utf-8",
    )

    lessons = performance_analytics.parse_lessons(path)

    assert lessons == [
        performance_analytics.LessonNote(
            lesson_id="claim-fidelity",
            stage="tailor",
            status="promoted",
            importance=9,
            tags=("truthfulness", "cv-tailor"),
        )
    ]


def test_render_markdown_prioritizes_suggestions_and_memory(tmp_path):
    report = performance_analytics.PerformanceReport(
        total=2,
        passes=1,
        failures=1,
        failures_by_stage={"tailor": 1},
        failures_by_signal={"truth-auditor": 1},
        recent_failures=[
            performance_analytics.EpisodeRecord(
                ts="2026-07-02T09:00:00Z",
                stage="tailor",
                signal="truth-auditor",
                passed=False,
                detail="Unsupported claim",
                input_ref="jobs/a/cv.md",
                run_id="job-a",
            )
        ],
        recovered_runs=[],
        lessons_by_stage={
            "tailor": [
                performance_analytics.LessonNote(
                    lesson_id="claim-fidelity",
                    stage="tailor",
                    status="promoted",
                    importance=9,
                    tags=("truthfulness",),
                )
            ]
        },
        recent_decisions=[],
        suggestions=["Before cv-tailor, use claim-fidelity."],
    )

    markdown = performance_analytics.render_markdown(report, generated_at="2026-07-03T00:00:00Z")

    assert "# Performance Analytics" in markdown
    assert "Episodes analyzed: 2" in markdown
    assert "## Improvement Suggestions" in markdown
    assert "Before cv-tailor, use claim-fidelity." in markdown
    assert "## Memory To Use Next" in markdown
    assert "claim-fidelity" in markdown


def test_write_default_report_updates_memory_performance(tmp_path):
    _write_jsonl(
        tmp_path / "memory" / "episodes.jsonl",
        [
            {
                "ts": "2026-07-02T09:00:00Z",
                "stage": "build",
                "signal": "watchdog",
                "pass": True,
                "detail": "green",
                "input_ref": "scripts/x.py",
                "run_id": "slice-a",
            }
        ],
    )

    out = performance_analytics.write_default_report(tmp_path, generated_at="2026-07-03T00:00:00Z")

    assert out == tmp_path / "memory" / "performance.md"
    assert "Episodes analyzed: 1" in out.read_text(encoding="utf-8")
