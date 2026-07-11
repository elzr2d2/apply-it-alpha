"""slug() — through the public function. Oracles are hand-derived from the spec
(CLAUDE.md: lowercase, non-alphanumeric runs -> single '-', strip leading/trailing),
NOT recomputed from the implementation regex."""
import pytest
from hypothesis import given, strategies as st

from add_job import slug

ALNUM = "abcdefghijklmnopqrstuvwxyz0123456789"

# input -> expected, each worked out by hand from the spec.
CASES = [
    ("Acme", "acme"),
    ("Acme Corp", "acme-corp"),
    ("QA/Automation Architect", "qa-automation-architect"),
    ("  Spaces  ", "spaces"),
    ("C++ & Go!", "c-go"),
    ("Node.js  v20", "node-js-v20"),
    ("--Leading--Trailing--", "leading-trailing"),
    ("Uber Cafe", "uber-cafe"),
    ("Über Café", "ber-caf"),   # only U / e-acute drop; b,e,r + c,a,f survive
    ("שלום", ""),      # Hebrew -> empty id (non-Latin risk, pinned)
    ("!!!", ""),
    ("", ""),
]


@pytest.mark.parametrize("inp,expected", CASES)
def test_slug_literals(inp, expected):
    assert slug(inp) == expected


@given(st.text())
def test_slug_invariants_hold_for_any_input(text):
    out = slug(text)
    assert out == out.lower()                         # always lowercase
    assert "--" not in out                            # runs collapse to one hyphen
    assert not out.startswith("-") and not out.endswith("-")  # stripped ends
    assert set(out) <= set(ALNUM + "-")               # only safe chars


@given(st.text(alphabet=ALNUM, min_size=1))
def test_slug_is_identity_on_already_clean_input(text):
    assert slug(text) == text
