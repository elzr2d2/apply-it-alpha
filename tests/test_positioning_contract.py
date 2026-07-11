"""Contract tests for the scorer branches the oracle does NOT grade (POSITIONING-SPEC DoD
§2 item 4): no-signal, weak/split-signal, and Tier-1 tie. The oracle fixtures only exercise
clean-signal JDs, so these synthetic strings isolate the fallback and tie-break branches in
`select_positioning_mode` directly.

Per SPEC §1 (resolved forks): weak/no signal must fall back to the anchor mode AND surface
low confidence — "never a silent guess" — and "Hybrid" must never be a scorer output. These
tests assert that CONTRACT (mode identity, confidence band, semantic `why` substring,
determinism), not the current literal confidence numbers, so a legal confidence retune
doesn't break them while a silent-guess regression still would.

Loads the scorer via importlib exactly like `tests/test_positioning_memory_firewall.py` and
`tests/oracle/run_oracle.py` do. Read-only against `scripts/positioning.py` — never modified.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCORER_FILE = REPO / "scripts" / "positioning.py"


def _load_scorer():
    spec = importlib.util.spec_from_file_location("positioning_contract_check", SCORER_FILE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


# --- Synthetic JD strings, each crafted to isolate exactly one fallback/tie branch ---------

# No Tier-1 pattern and no Tier-2 keyword anywhere in TIER1_PATTERNS/TIER2_PATTERNS matches
# this text (verified against scripts/positioning.py's pattern lists). Isolates the
# "neither tier fires at all" branch.
NO_SIGNAL_JD = (
    "We are looking for a friendly colleague to join our growing company. You will "
    "collaborate with stakeholders, attend meetings, and help improve customer happiness. "
    "Strong communication skills and a positive attitude are required. We offer great "
    "benefits and a supportive culture."
)

# No Tier-1 hit for any mode, but two Tier-2 terms fire for two different modes with equal
# tally (1 each): "developers" (AI SDLC / DevTools Tier-2) and "music" (AI Audio /
# Creator-Tech Tier-2). Isolates the "Tier-2 tally tied, top>0" split-signal branch.
SPLIT_SIGNAL_JD = (
    "We're hiring for a role that involves working with developers and enjoying music "
    "together. You'll join a small team focused on customer happiness and clear "
    "communication."
)

# Two Tier-1 phrases from two different modes fire with equal saturation (1 hit each):
# "test automation" (Automation / SDET) and "text to speech" (AI Audio / Creator-Tech).
# Isolates the "multiple Tier-1 modes fire" tie-break branch.
TIER1_TIE_JD = "We need a candidate for test automation and text to speech."


def test_no_signal_falls_back_to_anchor_mode_with_low_confidence():
    mod = _load_scorer()
    result = mod.select_positioning_mode(NO_SIGNAL_JD)

    assert result["mode"] == mod.ANCHOR_MODE
    assert result["confidence"] <= 0.3, "no-signal fallback must surface low confidence, never a silent guess"
    assert "no tier-1" in result["why"].lower()


def test_split_tier2_signal_falls_back_to_anchor_mode_with_low_confidence():
    mod = _load_scorer()
    result = mod.select_positioning_mode(SPLIT_SIGNAL_JD)

    assert result["mode"] == mod.ANCHOR_MODE
    assert result["confidence"] <= 0.3, "split-signal fallback must surface low confidence, never a silent guess"
    assert "split" in result["why"].lower()


def test_tier1_tie_resolves_to_a_stable_canonical_winner_with_higher_confidence():
    mod = _load_scorer()

    first = mod.select_positioning_mode(TIER1_TIE_JD)
    second = mod.select_positioning_mode(TIER1_TIE_JD)

    tied_modes = {"Automation / SDET", "AI Audio / Creator-Tech"}
    assert first["mode"] in tied_modes, "tie winner must be one of the modes that actually fired"
    assert first["mode"] in mod.MODES, "tie winner must be a canonical mode"
    assert first["mode"] != "Hybrid", "Hybrid must never be a scorer output (SPEC §1)"
    assert first["confidence"] >= 0.5, "a resolved Tier-1 tie is still a real signal, not a guess"
    assert "tie" in first["why"].lower()

    # Determinism: repeated calls on the identical JD must pick the identical winner.
    assert second["mode"] == first["mode"]
    assert second == first
