"""Tests for scripts/render.py — cv_tailored.md -> ATS-safe .docx + .pdf.

Run: `py -m pytest tests/test_render.py -v`  or  `py tests/test_render.py`.
"""
from __future__ import annotations
import importlib.util
import sys
from pathlib import Path

import pytest
from docx import Document

_spec = importlib.util.spec_from_file_location(
    "render", Path(__file__).resolve().parent.parent / "scripts" / "render.py")
render_mod = importlib.util.module_from_spec(_spec)
sys.modules["render"] = render_mod  # dataclasses needs the module registered before exec
_spec.loader.exec_module(render_mod)

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "cv_tailored_sample.md"
INLINE_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "cv_tailored_inline.md"


def _docx_text(docx_path: Path) -> str:
    doc = Document(str(docx_path))
    return "\n".join(p.text for p in doc.paragraphs)


def test_render_creates_nonempty_docx_and_pdf(tmp_path):
    docx_path, pdf_path = render_mod.render(FIXTURE, out_dir=tmp_path)

    assert docx_path.exists() and docx_path.stat().st_size > 0
    assert pdf_path.exists() and pdf_path.stat().st_size > 0
    assert docx_path.suffix == ".docx"
    assert pdf_path.suffix == ".pdf"


def test_docx_contains_key_fixture_content(tmp_path):
    docx_path, _ = render_mod.render(FIXTURE, out_dir=tmp_path)
    text = _docx_text(docx_path)

    assert "Jordan Rivers" in text                # name
    assert "Northwind Labs" in text                # company
    assert "Playwright" in text                    # skill
    assert "Cut regression suite runtime" in text  # achievement bullet preserved


def test_docx_has_no_tables(tmp_path):
    docx_path, _ = render_mod.render(FIXTURE, out_dir=tmp_path)
    doc = Document(str(docx_path))
    assert doc.tables == []  # ATS-safety: no tables allowed


def test_docx_uses_accent_color_for_heading_text(tmp_path):
    docx_path, _ = render_mod.render(FIXTURE, out_dir=tmp_path)
    doc = Document(str(docx_path))

    heading_run = doc.paragraphs[0].runs[0]
    assert str(heading_run.font.color.rgb) == "2F6F9F"


def test_pdf_page_count_reports_single_page_for_fixture(tmp_path):
    _, pdf_path = render_mod.render(FIXTURE, out_dir=tmp_path)
    assert render_mod.pdf_page_count(pdf_path) == 1


def test_render_defaults_out_dir_to_md_parent(tmp_path):
    md_copy = tmp_path / "cv_tailored.md"
    md_copy.write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")

    docx_path, pdf_path = render_mod.render(md_copy)

    assert docx_path.parent == tmp_path
    assert pdf_path.parent == tmp_path


def test_missing_file_raises():
    with pytest.raises(FileNotFoundError):
        render_mod.render(Path("does/not/exist/cv_tailored.md"))


def test_empty_markdown_raises(tmp_path):
    empty = tmp_path / "empty.md"
    empty.write_text("", encoding="utf-8")
    with pytest.raises(ValueError):
        render_mod.load_cv(empty)


def test_markdown_without_headings_raises(tmp_path):
    no_heading = tmp_path / "no_heading.md"
    no_heading.write_text("just a plain paragraph, no structure at all", encoding="utf-8")
    with pytest.raises(ValueError):
        render_mod.load_cv(no_heading)


def test_parse_markdown_skips_horizontal_rules():
    doc = render_mod.parse_markdown("# Name\n---\n## Summary\nText")
    assert [block.text for block in doc.blocks] == ["Name", "Summary", "Text"]


# --- parse_inline -----------------------------------------------------------------------------

def test_parse_inline_mixed_bold_and_plain():
    assert render_mod.parse_inline("a **b** c") == [("a ", False), ("b", True), (" c", False)]


def test_parse_inline_fully_bold():
    assert render_mod.parse_inline("**b**") == [("b", True)]


def test_parse_inline_no_markers_returns_single_plain_segment():
    assert render_mod.parse_inline("plain") == [("plain", False)]


def test_parse_inline_unbalanced_marker_is_literal_not_dropped():
    assert render_mod.parse_inline("a **b") == [("a **b", False)]


def test_parse_inline_only_markers_returns_empty_no_crash():
    assert render_mod.parse_inline("****") == []


@pytest.mark.parametrize("text", [
    "a **b** c",
    "**b**",
    "plain",
    "a **b",
    "****",
    "no bold at all here",
    "**start** middle **end**",
    "trailing unmatched ** marker",
])
def test_parse_inline_join_invariant_never_drops_text(text):
    """Reconstructing (dropping just the ** markers around bold, keeping unbalanced ** literal)
    must reproduce the original text exactly — proves no characters are ever silently dropped."""
    segments = render_mod.parse_inline(text)
    joined = "".join(seg for seg, _ in segments)
    # Balanced ** pairs are stripped (that's the point of bold); unbalanced ** stay literal
    # inside the single returned segment. Either way, only "**" characters may differ in count.
    assert joined.replace("*", "") == text.replace("*", "")


# --- inline bold rendering (docx + pdf) -------------------------------------------------------

def test_docx_renders_bold_span_and_strips_asterisks(tmp_path):
    docx_path, _ = render_mod.render(INLINE_FIXTURE, out_dir=tmp_path)
    doc = Document(str(docx_path))

    bold_runs = [r for p in doc.paragraphs for r in p.runs if r.bold]
    assert any(r.text == "LLMs & AI Agents:" for r in bold_runs)

    all_runs = [r for p in doc.paragraphs for r in p.runs]
    assert not any("**" in r.text for r in all_runs)

    full_text = "\n".join(p.text for p in doc.paragraphs)
    assert "Jordan Rivers" in full_text
    assert "AI Engineer | LLM Systems" in full_text
    assert "LLMs & AI Agents: built X" in full_text
    assert "**" not in full_text

    assert doc.tables == []


def test_pdf_renders_inline_bold_fixture_without_exception(tmp_path):
    _, pdf_path = render_mod.render(INLINE_FIXTURE, out_dir=tmp_path)
    assert pdf_path.exists() and pdf_path.stat().st_size > 0


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
