"""Evidence-pack preselector (token-waste roadmap item 3, subtask 1).

Deterministic and READ-ONLY: this module never writes a file, never calls
`store.write_artifact` / `store.read_profile` (callers pass it plain strings), and never imports
`anthropic` or calls any AI service. It exists to shrink the context a generation prompt needs by
preselecting the subset of `profile/cv_master.md` content lines that are actually salient to a
given job description, plus a small set of "banned broadening" reminders drawn from past
truth-audit failures.

Tokenization is reused verbatim from `scoring.py` (`_terms`) so JD-salience scoring stays a single
source of truth across the coverage heuristic and this preselector.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from .. import config
from .scoring import _terms

_LESSON_ID = "2026-07-02-tailor-literal-claim-fidelity"

# Distilled substance of lesson `2026-07-02-tailor-literal-claim-fidelity`, used only if
# memory/lessons.md is missing, the lesson section can't be found, or parsing is at all brittle.
_FALLBACK_BANNED_NOTES: tuple[str, ...] = (
    "Preserve every master-CV duration/permanence/scope qualifier (e.g. \"temporarily\", "
    "\"covered during\", \"interim\") verbatim -- never promote a covered/interim responsibility "
    "into a held job title.",
    "When rewording a skill term toward JD vocabulary, substitute only a strict synonym -- never "
    "a superset or plural that implies more scope than the master line actually states.",
    "Never widen singular to plural or single-agent to multi-agent phrasing, even if the JD uses "
    "the broader term.",
)


@dataclass(frozen=True)
class EvidenceItem:
    """One preselected master-CV content line, verbatim, plus which JD terms it matched."""

    id: str  # "E1", "E2", ... sequential in master-line order among SELECTED items
    text: str  # exact master content line, verbatim (no paraphrasing)
    matched_terms: tuple[str, ...]


@dataclass(frozen=True)
class EvidencePack:
    items: tuple[EvidenceItem, ...]
    banned_notes: tuple[str, ...]
    fallback: bool = False  # True when zero JD-term overlap forced the full master in


def build_pack(
    master_md: str,
    jd_md: str,
    analysis_md: str | None = None,
    *,
    banned_notes: tuple[str, ...] | None = None,
) -> EvidencePack:
    """Preselect the master-CV content lines salient to `jd_md`.

    A "content line" is a non-blank stripped line of `master_md`. A line is selected if it shares
    at least one of the JD's top-40 salient terms (same `Counter.most_common(40)` cut as
    `scoring.coverage_score`). If selection is empty (e.g. empty JD, or zero term overlap), the
    pack falls back to ALL content lines (each with `matched_terms=()`) -- an empty pack is never
    returned as long as `master_md` has at least one content line. This fallback is never silent:
    `EvidencePack.fallback` is set True whenever it fires (surfaced in `render_pack` output and,
    for the api-mode generation stage, in the pipeline's SSE stream) -- the shrink is inactive but
    that must be observable, not swallowed.

    `analysis_md` is accepted for interface stability with the caller contract but is not
    consulted in this slice.
    """
    content_lines = [line.strip() for line in (master_md or "").splitlines() if line.strip()]

    jd_counts = Counter(_terms(jd_md or ""))
    salient_order = [term for term, _ in jd_counts.most_common(40)]
    salient_set = set(salient_order)

    selected: list[tuple[str, tuple[str, ...]]] = []
    for line in content_lines:
        line_terms = set(_terms(line))
        matched = tuple(t for t in salient_order if t in salient_set and t in line_terms)
        if matched:
            selected.append((line, matched))

    if selected:
        rows = selected
    else:
        rows = [(line, ()) for line in content_lines]

    items = tuple(
        EvidenceItem(id=f"E{i + 1}", text=text, matched_terms=matched)
        for i, (text, matched) in enumerate(rows)
    )

    notes = banned_notes if banned_notes is not None else default_banned_notes()
    return EvidencePack(items=items, banned_notes=tuple(notes), fallback=not selected)


def render_pack(pack: EvidencePack) -> str:
    """Render a deterministic text block suitable for inlining into a generation prompt."""
    lines = ["EVIDENCE PACK (the ONLY facts you may use -- reword these lines, invent nothing):"]
    if pack.fallback:
        lines.append(
            "[FALLBACK: zero JD-term overlap -- full master CV inlined, token shrink inactive]"
        )
    for item in pack.items:
        suffix = f"  (matches: {', '.join(item.matched_terms)})" if item.matched_terms else ""
        lines.append(f"[{item.id}] {item.text}{suffix}")
    lines.append("")
    lines.append("BANNED BROADENING (do not repeat these recorded failures):")
    for note in pack.banned_notes:
        lines.append(f"- {note}")
    return "\n".join(lines)


def default_banned_notes() -> tuple[str, ...]:
    """Best-effort extraction of the "do-differently" guidance for lesson
    `2026-07-02-tailor-literal-claim-fidelity` from `<repo>/memory/lessons.md`. Falls back to a
    constant tuple distilled from that lesson's substance if the file is missing, the lesson
    section can't be found, or parsing is at all brittle. Never raises; always non-empty.
    """
    try:
        path = config.REPO_ROOT / "memory" / "lessons.md"
        text = path.read_text(encoding="utf-8")
        note = _extract_do_differently(text)
        return (note,) if note else _FALLBACK_BANNED_NOTES
    except Exception:
        return _FALLBACK_BANNED_NOTES


def _extract_do_differently(text: str) -> str | None:
    """Pull the literal "do-differently" text for `_LESSON_ID` out of lessons.md. Returns None
    (never raises) if the lesson id or the do-differently marker can't be confidently located."""
    if _LESSON_ID not in text:
        return None
    section = text[text.index(_LESSON_ID):]

    marker = "**do-differently:**"
    if marker not in section:
        return None
    tail = section[section.index(marker) + len(marker):]

    end = tail.find("- **evidence:**")
    if end == -1:
        end = tail.find("\n---")
    if end == -1:
        end = len(tail)

    body = " ".join(tail[:end].split())
    return body or None
