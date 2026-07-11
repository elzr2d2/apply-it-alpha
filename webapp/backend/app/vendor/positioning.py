"""Positioning-mode selection (v1) — pick the one truthful resume angle for a JD.

`select_positioning_mode(jd_text, company=None)` returns the single positioning mode
apply-it should foreground for a job, with a confidence and a human-readable reason, so
`tailor-cv` knows which truthful angle to lead with. See `.planning/POSITIONING-SPEC.md`.

Design — prioritized rule tiers (role-noun first):
  Tier 1 — strong ROLE-noun / domain-noun phrases that decide outright. The insight (also
  in the spec's own Verbit reasoning) is that the ROLE decides, not the company: a
  test-automation role at a speech company is still SDET; an ML-platform role at a
  creator-tech company is still Platform.
  Tier 2 — weaker keyword tallies used only (a) to break a Tier-1 tie between two modes
  that both fired, or (b) to pick a winner when no Tier-1 signal fired at all.
  No signal at all (neither tier fires) -> anchor mode with low confidence, never a guess.

v1 is JD-text-only (SPEC §1 resolved forks); `company` is accepted but unused. "Hybrid" is
never an output. Deterministic, stdlib-only, Python >= 3.11.
"""
from __future__ import annotations

import re

MODES: list[str] = [
    "AI SDLC / DevTools",
    "AI Audio / Creator-Tech",
    "Automation / SDET",
    "AI Platform / Internal Tools",
]

# The anchor mode is the strongest true differentiator to fall back on when the signal
# is weak or absent (SPEC §1, resolved forks). AI SDLC / DevTools is the widest, most
# general-purpose "AI-for-software" bucket, so it is the safest silent-guess-free default.
ANCHOR_MODE = "AI SDLC / DevTools"


def _compile(patterns: list[str]) -> list[re.Pattern[str]]:
    return [re.compile(p, re.IGNORECASE) for p in patterns]


# --- Tier 1: strong role-noun / domain-noun phrases that decide outright -------------
# Each phrase here is specific enough that, on its own, it should settle the mode.
TIER1_PATTERNS: dict[str, list[re.Pattern[str]]] = {
    "Automation / SDET": _compile([
        r"\bsdet\b",
        r"\btest\s*automation\b",
        r"\bautomation\s+(?:engineer|qa|test)",
        r"\bqa\s+(?:and|&)\s+automation\b",
        r"\bautomated?\s+test(?:s|ing)?\s+framework",
        r"\bqa\s+engineer\b",
        r"\be2e\s+(?:test|framework|regression)",
        r"\btest\s+(?:plan|case)\s+design\b",
        r"\bmanual\s+and\s+automated\s+test",
    ]),
    "AI Audio / Creator-Tech": _compile([
        r"\btext[\s-]to[\s-]speech\b",
        r"\btts\b",
        r"\bspeech\s+synthesis\b",
        r"\b(?:generative\s+)?ai[\s-]?(?:powered\s+)?music\b",
        r"\bmusic\s+(?:generation|technology|production)\b",
        r"\baudio\s+engineering\b",
        r"\bsound\s+design\b",
        r"\bdaw\b",
        r"\bvirtual\s+musicians?\b",
        r"\bmusic\s+creators?\b",
        r"\bcreator[\s-]tools?\b",
        r"\bcreator[\s-]facing\b",
        r"\bcreator[\s-]platform\b",
    ]),
    "AI SDLC / DevTools": _compile([
        r"\bcode\s+review\b",
        r"\bcoding\s+assistant\b",
        r"\bautocomplete\b",
        r"\bcodebase\s+retrieval\b",
        r"\bdeveloper\s+tool(?:s|ing)?\b",
        r"\bdev[\s-]?tool(?:s|ing)?\b",
        r"\b(?:across|through|elevate).{0,40}\bsdlc\b",
        r"\bcode\s+completion\b",
        r"\bopen[\s-]source\s+(?:developer|product)\b",
        r"\bide\s+(?:plugin|extension|integration)\b",
    ]),
    "AI Platform / Internal Tools": _compile([
        r"\bml\s+platform\b",
        r"\bml\s+infrastructure\b",
        r"\binternal\s+tools?\b",
        r"\binternal\s+platforms?\b",
        r"\bapplicative\s+infrastructure\b",
        r"\bplatform\s+engineer(?:ing)?\b",
        r"\bshared\s+(?:services|infrastructure|backend\s+systems)\b",
        r"\bobservability\b",
        r"\bframeworks?,?\s+sdks?\b",
        r"\bapp[\s-]level\s+infra\b",
    ]),
}

# --- Tier 2: weaker keyword tallies (tie-break / no-Tier-1 fallback) -----------------
TIER2_PATTERNS: dict[str, list[re.Pattern[str]]] = {
    "Automation / SDET": _compile([
        r"\bplaywright\b",
        r"\bselenium\b",
        r"\bcypress\b",
        r"\bregression\s+test",
        r"\btestim\b",
        r"\bqa\b",
        r"\bquality\s+assurance\b",
        r"\bbug\s+fixes?\b",
        r"\bsanity\s+test",
    ]),
    "AI Audio / Creator-Tech": _compile([
        r"\baudio\b",
        r"\bmusic\b",
        r"\bcreators?\b",
        r"\bmedia[\s-]heavy\b",
        r"\bcontent\s+creators?\b",
        r"\bsound\b",
    ]),
    "AI SDLC / DevTools": _compile([
        r"\bsdlc\b",
        r"\bide\b",
        r"\bgithub\b",
        r"\bopen[\s-]source\b",
        r"\bcode\s+quality\b",
        r"\bvibe\s+coding\b",
        r"\bdevelopers?\b",
    ]),
    "AI Platform / Internal Tools": _compile([
        r"\bplatform\b",
        r"\binfra(?:structure)?\b",
        r"\bmicroservices\b",
        r"\bsdk\b",
        r"\breliability\b",
        r"\bdata\s+pipelines?\b",
        r"\btooling\b",
        r"\bframeworks?\b",
    ]),
}


class _ScoreBoard:
    """Plain holder for per-mode Tier-1/Tier-2 scoring results (avoids dataclass to
    keep this module import-safe when loaded via importlib.util outside sys.modules)."""

    def __init__(self) -> None:
        self.tier1_hits: dict[str, list[str]] = {}
        self.tier2_counts: dict[str, int] = {}
        self.tier2_terms: dict[str, list[str]] = {}


def _score(jd_text: str) -> _ScoreBoard:
    board = _ScoreBoard()
    for mode in MODES:
        hits = [p.pattern for p in TIER1_PATTERNS[mode] if p.search(jd_text)]
        if hits:
            board.tier1_hits[mode] = hits
        terms = [p.pattern for p in TIER2_PATTERNS[mode] if p.search(jd_text)]
        board.tier2_counts[mode] = len(terms)
        board.tier2_terms[mode] = terms
    return board


def _clean(pattern: str) -> str:
    """Turn a regex fragment into a human-readable signal name for `why`."""
    text = re.sub(r"\\b|\\s\+|\(\?:|\)\?|\)|\(|\?|\+|\$|\^", " ", pattern)
    text = text.replace("\\", "")
    return re.sub(r"\s+", " ", text).strip()


def select_positioning_mode(jd_text: str, company: str | None = None) -> dict:
    """Return {mode, confidence, runner_up, why}.

    Tier 1 (strong role/domain-noun phrases) decides outright when exactly one mode
    has Tier-1 hits. If multiple modes have Tier-1 hits, or none do, Tier-2 keyword
    tallies break the tie / pick a winner. If neither tier produces any signal at
    all, fall back to ANCHOR_MODE with low confidence rather than guess.

    Args:
        jd_text: raw job description text.
        company: unused in v1 (JD-text-only per SPEC §1 resolved forks).

    Returns:
        dict with keys mode, confidence (0-1), runner_up, why.
    """
    board = _score(jd_text or "")

    tier1_modes = list(board.tier1_hits.keys())

    if len(tier1_modes) == 1:
        winner = tier1_modes[0]
        signal = _clean(board.tier1_hits[winner][0])
        # Clean Tier-1-only decision: high confidence. Slightly reduce if Tier-2
        # meaningfully favors a different mode (mixed signal), but never below 0.7.
        runner_up_pool = [m for m in MODES if m != winner]
        runner_up = max(runner_up_pool, key=lambda m: board.tier2_counts[m])
        margin_penalty = 0.0
        if board.tier2_counts[runner_up] > board.tier2_counts[winner] + 1:
            margin_penalty = 0.1
        confidence = round(0.9 - margin_penalty, 2)
        return {
            "mode": winner,
            "confidence": confidence,
            "runner_up": runner_up,
            "why": f"role-noun signal: '{signal}'",
        }

    if len(tier1_modes) > 1:
        # Multiple Tier-1 hits: specificity first. The number of *distinct* Tier-1
        # phrases that fired is a proxy for how saturated the JD is in that domain's
        # own vocabulary (e.g. a JD mentioning "text to speech" AND "TTS API" is more
        # saturated in Audio than a JD that only mentions "platform team" once for
        # Platform). Only fall back to the generic Tier-2 tally when Tier-1
        # saturation itself is tied.
        ranked = sorted(
            tier1_modes,
            key=lambda m: (len(board.tier1_hits[m]), board.tier2_counts[m]),
            reverse=True,
        )
        winner = ranked[0]
        runner_up = ranked[1] if len(ranked) > 1 else next(
            m for m in MODES if m != winner
        )
        winner_sat = len(board.tier1_hits[winner])
        runner_sat = len(board.tier1_hits[runner_up])
        top = board.tier2_counts[winner]
        second = board.tier2_counts[runner_up]
        sat_margin = winner_sat - runner_sat
        tally_margin = top - second
        confidence = round(min(0.85, 0.55 + 0.1 * sat_margin + 0.03 * tally_margin), 2)
        signal = _clean(board.tier1_hits[winner][0])
        reason = (
            f"role-noun tie broken by domain-signal density: '{signal}' "
            f"({winner_sat} Tier-1 hits vs {runner_sat} for {runner_up})"
            if sat_margin > 0
            else f"role-noun tie broken by keyword tally: '{signal}' + {top} supporting term(s)"
        )
        return {
            "mode": winner,
            "confidence": max(confidence, 0.5),
            "runner_up": runner_up,
            "why": reason,
        }

    # No Tier-1 signal anywhere: decide by Tier-2 tally alone.
    ranked = sorted(MODES, key=lambda m: board.tier2_counts[m], reverse=True)
    winner = ranked[0]
    runner_up = ranked[1]
    top = board.tier2_counts[winner]
    second = board.tier2_counts[runner_up]

    if top == 0:
        # No signal at all anywhere: anchor mode, low confidence, never a silent guess.
        return {
            "mode": ANCHOR_MODE,
            "confidence": 0.2,
            "runner_up": runner_up,
            "why": "no Tier-1 or Tier-2 signal found; falling back to anchor mode",
        }

    margin = top - second
    if margin == 0:
        # Weak/split signal: anchor mode with low confidence per SPEC resolved forks.
        return {
            "mode": ANCHOR_MODE,
            "confidence": 0.25,
            "runner_up": runner_up,
            "why": "Tier-2 signal split with no clear leader; falling back to anchor mode",
        }

    confidence = round(min(0.65, 0.35 + 0.08 * margin), 2)
    top_terms = ", ".join(_clean(t) for t in board.tier2_terms[winner][:2])
    return {
        "mode": winner,
        "confidence": confidence,
        "runner_up": runner_up,
        "why": f"keyword tally only (no Tier-1 hit): {top_terms or 'weak match'}",
    }
