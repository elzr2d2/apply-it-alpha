"""Unit tests for the deterministic, read-only evidence-pack preselector (token-waste roadmap
item 3, subtask 1). NO AI call, NO file write anywhere in this suite."""
from app.services import evidence_pack as ep

MASTER = (
    "## Experience\n"
    "- Backend engineer at Acme Corp using Python and FastAPI\n"
    "- Painted watercolor landscapes as a hobby\n"
    "- Built payment service handling requests with PostgreSQL\n"
)

JD = "We need a backend engineer skilled in Python FastAPI and PostgreSQL for payment systems."

BANNED = ("Never widen singular to plural.", "Never invent a title from a covered role.")


# ---- 1. empty pack is never returned ---------------------------------------

def test_empty_jd_falls_back_to_all_master_lines():
    pack = ep.build_pack(MASTER, "", banned_notes=BANNED)
    content_lines = [ln.strip() for ln in MASTER.splitlines() if ln.strip()]
    assert len(pack.items) > 0
    assert len(pack.items) == len(content_lines)
    assert [it.text for it in pack.items] == content_lines
    assert all(it.matched_terms == () for it in pack.items)


def test_jd_with_zero_term_overlap_falls_back_to_all_master_lines():
    jd_no_overlap = "Please water the office plants daily and feed the goldfish."
    pack = ep.build_pack(MASTER, jd_no_overlap, banned_notes=BANNED)
    content_lines = [ln.strip() for ln in MASTER.splitlines() if ln.strip()]
    assert len(pack.items) == len(content_lines)


# ---- 2. selection path is a strict, correctly-matched subset ---------------

def test_selection_is_strict_subset_with_correct_matched_terms():
    pack = ep.build_pack(MASTER, JD, banned_notes=BANNED)
    content_lines = [ln.strip() for ln in MASTER.splitlines() if ln.strip()]

    assert 0 < len(pack.items) < len(content_lines)
    for item in pack.items:
        assert item.matched_terms, f"selected item {item.id} must record >=1 matched term"

    texts = {it.text for it in pack.items}
    assert "## Experience" not in texts
    assert "- Painted watercolor landscapes as a hobby" not in texts

    backend_item = next(it for it in pack.items if "Backend engineer" in it.text)
    assert {"backend", "engineer", "python", "fastapi"} <= set(backend_item.matched_terms)

    payment_item = next(it for it in pack.items if "Built payment service" in it.text)
    assert {"payment", "postgresql"} <= set(payment_item.matched_terms)


# ---- 3. deterministic ids ---------------------------------------------------

def test_same_inputs_produce_identical_pack():
    pack1 = ep.build_pack(MASTER, JD, banned_notes=BANNED)
    pack2 = ep.build_pack(MASTER, JD, banned_notes=BANNED)
    assert pack1 == pack2
    assert [it.id for it in pack1.items] == [f"E{i + 1}" for i in range(len(pack1.items))]


# ---- 4. render_pack output shape -------------------------------------------

def test_render_pack_contains_every_id_and_both_headers():
    pack = ep.build_pack(MASTER, JD, banned_notes=BANNED)
    rendered = ep.render_pack(pack)

    assert "EVIDENCE PACK" in rendered
    assert "BANNED BROADENING" in rendered
    for item in pack.items:
        assert f"[{item.id}]" in rendered
    for note in BANNED:
        assert note in rendered


def test_render_pack_omits_matches_suffix_when_no_terms_matched():
    pack = ep.build_pack(MASTER, "", banned_notes=BANNED)  # fallback path -> matched_terms == ()
    rendered = ep.render_pack(pack)
    assert "(matches:" not in rendered


# ---- 5. explicit banned_notes override is honored verbatim ----------------

def test_explicit_banned_notes_used_verbatim_without_calling_default(monkeypatch):
    def _boom():
        raise AssertionError("default_banned_notes must not be called when banned_notes is given")

    monkeypatch.setattr(ep, "default_banned_notes", _boom)
    pack = ep.build_pack(MASTER, JD, banned_notes=BANNED)
    assert pack.banned_notes == BANNED


# ---- 6. default_banned_notes always returns a non-empty tuple -------------

def test_default_banned_notes_returns_nonempty_tuple():
    notes = ep.default_banned_notes()
    assert isinstance(notes, tuple)
    assert len(notes) > 0
    assert all(isinstance(n, str) and n.strip() for n in notes)


# ---- 7. zero-overlap fallback is flagged, never silent ---------------------

def test_zero_overlap_fallback_is_flagged():
    pack = ep.build_pack("- Python work\n- SQL work", "zzz qqq unrelated")
    assert pack.fallback is True
    assert "FALLBACK" in ep.render_pack(pack)


def test_normal_selection_not_flagged():
    pack = ep.build_pack("- Python work", "Python role")
    assert pack.fallback is False
    assert "FALLBACK" not in ep.render_pack(pack)
