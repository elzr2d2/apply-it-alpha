"""Fail-closed truth-audit gate (A3) — the ONE place that decides PASS/FAIL for a drafted
artifact against the master CV (ADR-0006 invariant 5, the truthfulness law).

CONTRACT: `verdict()` (and `verdict_for_current_mode()`) NEVER raise to their caller and NEVER
return anything other than the two literal strings "PASS" or "FAIL". Any exception, timeout,
empty/whitespace draft with nothing to stand behind, unparseable model response, missing API
key, or unknown mode resolves to "FAIL" — there is no code path that silently returns PASS on
error. This is the enforcement point for the truthfulness law once a real model writes drafts.

Strategy per `config.ai_mode()`:
    mock -> `pipeline.audit_reorder`   deterministic select/reorder subset check (free, no model,
                                        unchanged mock semantics so existing tests stay green)
    cli  -> `_deterministic_verdict`   per-claim term-overlap heuristic (`evaluate_claims`); no
                                        live model call through this module for the CLI runner
    api  -> `_api_verdict`             a strict rubric prompt sent through `services.ai.complete`
                                        (text-only, no tools, never called in tests except via a
                                        monkeypatched fake)

Callers should prefer `verdict_for_current_mode()`, which reads `config.ai_mode()` so there is
exactly one seam translating mode -> strategy.
"""
from __future__ import annotations

import re

from .. import config
from . import ai, pipeline, scoring, usage_telemetry

PASS = "PASS"
FAIL = "FAIL"

# config.ai_mode() -> audit strategy name.
_MODE_TO_STRATEGY = {
    "mock": "mock",
    "cli": "deterministic",
    "api": "api",
}


def evaluate_claims(draft_md: str, master_md: str, cap: int = 12) -> list[dict]:
    """Per-bullet supported/unsupported check: for every factual bullet line in `draft_md`, is
    its wording backed by at least half of its salient terms appearing in `master_md`?

    Extracted so `review.py` (the review-page display) and `_deterministic_verdict` (the `cli`
    audit strategy) share ONE implementation instead of two independently-drifting heuristics.
    """
    if not draft_md:
        return []
    master = (master_md or "").lower()
    out: list[dict] = []
    for line in draft_md.splitlines():
        s = line.strip()
        if not s.startswith(("-", "*")) or len(s) < 6:
            continue
        text = re.sub(r"^[-*]\s*|\*\*", "", s).strip()
        terms = [t for t in scoring._terms(text) if len(t) > 3][:6]
        supported = bool(terms) and sum(1 for t in terms if t in master) >= max(1, len(terms) // 2)
        out.append({
            "claim_text": text[:160],
            "master_cv_lines": "matched" if supported else "not found in master CV",
            "verdict": "supported" if supported else "unsupported",
        })
        if len(out) >= cap:
            break
    return out


def _deterministic_verdict(master_md: str, draft_md: str) -> str:
    """`cli` strategy: FAIL if the draft is blank, or if ANY factual claim is unsupported."""
    if not (draft_md or "").strip():
        return FAIL
    claims = evaluate_claims(draft_md, master_md, cap=10_000)
    if any(c["verdict"] == "unsupported" for c in claims):
        return FAIL
    return PASS


_RUBRIC_SYSTEM = (
    "You are a strict truthfulness auditor for a job-application draft (CV or cover letter). "
    "Every factual claim in the draft -- skill, tool, employer, date, metric, title, or "
    "seniority level -- must be directly supported by the master CV given below. The draft may "
    "only SELECT, REORDER, and REWORD facts that already exist in the master CV; it must never "
    "add, imply, or exaggerate a skill, tool, employer, date, metric, title, or seniority level "
    "that is not present in the master CV. If even ONE factual claim in the draft is unsupported "
    "by the master CV, the verdict is FAIL. Respond with EXACTLY one word, PASS or FAIL, and "
    "nothing else."
)


def _build_system_blocks(master_md: str) -> list[dict]:
    """Static, byte-identical audit prefix (rubric + master CV) as cacheable system blocks.

    The master CV is the ground truth for EVERY audit of every draft in a session, so it is
    marked ephemeral-cacheable; only the variable draft travels in the user message."""
    return [
        {"type": "text", "text": _RUBRIC_SYSTEM},
        {"type": "text",
         "text": f"MASTER CV (ground truth -- the only source of facts allowed in the draft):\n{master_md}",
         "cache_control": {"type": "ephemeral"}},
    ]


def _build_prompt(draft_md: str, kind: str) -> str:
    return (f"DRAFT {kind.upper()} TO AUDIT:\n{draft_md}\n\n"
            "Verdict (PASS or FAIL only):")


def _parse_model_verdict(text: str) -> str:
    cleaned = (text or "").strip().strip(".!").upper()
    if cleaned == PASS:
        return PASS
    if cleaned == FAIL:
        return FAIL
    raise ValueError(f"unparseable truth-audit verdict from model: {text!r}")


def _api_verdict(master_md: str, draft_md: str, kind: str) -> str:
    """`api` strategy: a live Anthropic call (text-only, no tools) via `services.ai.complete`.
    Never invoked in tests except through a monkeypatched fake -- no network, no anthropic
    install required."""
    if not (draft_md or "").strip():
        raise ValueError("empty draft cannot be truth-audited")
    prompt = _build_prompt(draft_md, kind)
    metrics: dict = {}
    response = ai.complete(prompt, system=_build_system_blocks(master_md), max_tokens=8,
                           usage_sink=metrics.update, model=config.anthropic_audit_model())
    verdict = _parse_model_verdict(response)
    if metrics:
        usage_telemetry.record("truth_audit", metrics, passed=(verdict == PASS))
    return verdict


def _api_verdict_two_tier(master_md: str, draft_md: str, kind: str) -> str:
    """`api` strategy with a deterministic fast-FAIL pre-gate (token-waste roadmap item 4).

    Tier 1 reuses the SAME heuristic the cli strategy uses. It is fast-FAIL ONLY: a deterministic
    PASS is DISCARDED and control falls through to Tier 2. There is no path where the deterministic
    check alone yields PASS -- the live model audit remains the verdict of record (ADR-0006 inv 5).
    """
    if _deterministic_verdict(master_md, draft_md) == FAIL:
        return FAIL
    return _api_verdict(master_md, draft_md, kind)


def verdict(master_md: str, draft_md: str, kind: str, mode: str) -> str:
    """Return "PASS" or "FAIL" for `draft_md` against `master_md`, using the strategy mapped
    from `mode` (see `_MODE_TO_STRATEGY`). NEVER raises: any exception, unknown mode, unparseable
    model output, or missing API key resolves to "FAIL"."""
    try:
        strategy = _MODE_TO_STRATEGY[mode]
        if strategy == "mock":
            return pipeline.audit_reorder(master_md, draft_md)
        if strategy == "deterministic":
            return _deterministic_verdict(master_md, draft_md)
        if strategy == "api":
            return _api_verdict_two_tier(master_md, draft_md, kind)
        return FAIL  # unreachable given _MODE_TO_STRATEGY's values, but fail-closed regardless
    except Exception:
        return FAIL


def verdict_for_current_mode(master_md: str, draft_md: str, kind: str) -> str:
    """Convenience seam: reads `config.ai_mode()` so callers never need to know about modes."""
    try:
        mode = config.ai_mode()
    except Exception:
        return FAIL
    return verdict(master_md, draft_md, kind, mode)


def gate_baseline_for_current_mode(rev1_md: str, master_md: str) -> str:
    """Ground truth for the re-audit gates (apply / adjust), selected by audit strategy.

    The mock strategy audits a structural reorder, so its baseline is the artifact the reorder
    derived from (rev_no 1 -- unchanged mock semantics). The claim-based strategies (cli, api)
    audit FACTUAL claims, and their ground truth is always the master CV: rev_no 1 may itself be
    an unapplied, unattested pipeline draft (S4 live catch #6 -- a truncated first draft
    false-FAILed a complete later draft, and a fabrication repeated from rev 1 would
    self-certify). Fail-closed: on any mode-read error, prefer the master CV, the stricter
    ground truth."""
    try:
        if config.ai_mode() == "mock":
            return rev1_md
    except Exception:
        pass
    return master_md
