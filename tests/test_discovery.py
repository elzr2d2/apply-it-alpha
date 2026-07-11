"""Tests for scripts/discovery.generate_dorks.

Expected substrings are independent literals taken from the spec, NOT recomputed from
MODE_KEYWORDS — so the test can actually disagree with the code (no tautology).
Run: `py -m pytest tests/test_discovery.py`  or  `py tests/test_discovery.py`.
"""
from __future__ import annotations
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "discovery", Path(__file__).resolve().parent.parent / "scripts" / "discovery.py")
discovery = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(discovery)
generate_dorks = discovery.generate_dorks


def test_sdet_query_has_role_keyword_host_and_geo():
    qs = generate_dorks("Automation / SDET")
    board = qs[0]
    assert "SDET" in board                    # independent literal from spec
    assert "site:greenhouse.io" in board
    assert "Israel" in board


def test_audio_mode_uses_audio_keywords():
    board = generate_dorks("AI Audio / Creator-Tech")[0]
    assert "audio" in board and "speech" in board


def test_linkedin_query_targets_public_jobs_not_scrape():
    qs = generate_dorks("AI SDLC / DevTools")
    assert any(q.startswith("site:linkedin.com/jobs") for q in qs)


def test_companies_add_targeted_query():
    qs = generate_dorks("AI Audio / Creator-Tech", companies=["Aiode", "Verbit"])
    assert any("Aiode" in q and "Verbit" in q for q in qs)
    assert len(qs) == 3


def test_north_geo_switches_region():
    board = generate_dorks("Automation / SDET", geo="North")[0]
    assert "Haifa" in board and "Israel" not in board


def test_geo_terms_override_named_preset():
    board = generate_dorks("Automation / SDET", geo="Israel",
                           geo_terms=["Herzliya", "Ramat Gan"])[0]
    assert "Herzliya" in board and "Ramat Gan" in board
    assert "Israel" not in board          # raw terms replace the preset, not append


def test_geo_terms_phrase_quote_multiword():
    board = generate_dorks("Automation / SDET", geo_terms=["Tel Aviv", "Herzliya"])[0]
    assert '"Tel Aviv"' in board          # multi-word auto-quoted (else Google AND's the tokens)
    assert '"Herzliya"' not in board      # single word left bare


def test_geo_none_omits_geo_clause():
    board = generate_dorks("Automation / SDET", geo=None)[0]
    assert "Israel" not in board and "Haifa" not in board
    assert "SDET" in board                # keywords + host still present
    assert "site:greenhouse.io" in board


def test_unknown_named_geo_still_raises():
    try:
        generate_dorks("Automation / SDET", geo="Mars")
    except ValueError:
        return
    raise AssertionError("expected ValueError for unknown named geo")


def test_unknown_mode_raises():
    try:
        generate_dorks("Rockstar Ninja")
    except ValueError:
        return
    raise AssertionError("expected ValueError for unknown mode")


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    passed = 0
    for fn in fns:
        fn(); print(f"PASS: {fn.__name__}"); passed += 1
    print(f"=== {passed}/{len(fns)} passed ===")
