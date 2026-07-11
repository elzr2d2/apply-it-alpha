#!/usr/bin/env python3
"""Render a tailored CV markdown file into ATS-safe .docx and .pdf files.

apply-it never submits applications; this script only produces the document files a human
attaches to an application. Input is a `cv_tailored.md` in the same structure as
`profile/cv_master.md` (# name/tagline, ## section headings, ### experience entries, - bullets,
plain paragraphs). No AI calls — pure formatting glue.

ATS-safety: single linear column, no tables/text boxes/images/headers/footers, standard fonts,
black text, real bullet points.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path

from docx import Document
from docx.shared import Inches, Pt, RGBColor
from fpdf import FPDF

FONT_NAME = "Calibri"
PDF_FONT = "Helvetica"  # fpdf2 core font; Calibri/Arial aren't bundled, Helvetica is ATS-safe too
ACCENT_RGB = (47, 111, 159)  # sampled from the reference résumé PDF in profile/
LIGHT_RULE_RGB = (216, 230, 242)
DOCX_BODY_PT = 9.2
PDF_BODY_PT = 8.2
PDF_LINE_HEIGHT = 4.1


@dataclass
class Block:
    """One parsed unit of the CV: a heading, a bullet, or a paragraph."""
    kind: str  # "h1" | "h2" | "h3" | "bullet" | "para"
    text: str


@dataclass
class CvDocument:
    """Ordered blocks parsed from a cv_tailored.md file."""
    blocks: list[Block] = field(default_factory=list)


def parse_markdown(text: str) -> CvDocument:
    """Parse standard markdown (#/##/### headings, '- ' bullets, paragraphs) into a CvDocument.

    Raises ValueError if the input is empty or has no headings (malformed CV) — fail loud
    rather than silently emitting a blank document.
    """
    if not text.strip():
        raise ValueError("input markdown is empty")

    doc = CvDocument()
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line in {"---", "***", "___"}:
            continue
        if line.startswith("### "):
            doc.blocks.append(Block("h3", line[4:].strip()))
        elif line.startswith("## "):
            doc.blocks.append(Block("h2", line[3:].strip()))
        elif line.startswith("# "):
            doc.blocks.append(Block("h1", line[2:].strip()))
        elif line.startswith("- ") or line.startswith("* "):
            doc.blocks.append(Block("bullet", line[2:].strip()))
        elif line.startswith(">"):
            continue  # skip markdown blockquote notes (e.g. master-CV template comments)
        else:
            doc.blocks.append(Block("para", line))

    if not any(b.kind in ("h1", "h2") for b in doc.blocks):
        raise ValueError("no headings found; input does not look like a CV")

    return doc


def load_cv(md_path: Path) -> CvDocument:
    """Read and parse a cv_tailored.md file. Raises FileNotFoundError if missing."""
    if not md_path.exists():
        raise FileNotFoundError(f"CV markdown not found: {md_path}")
    return parse_markdown(md_path.read_text(encoding="utf-8"))


def parse_inline(text: str) -> list[tuple[str, bool]]:
    """Split text on `**bold**` markers into ordered (segment, is_bold) pairs, asterisks removed.

    Each `**` toggles bold on/off for subsequent text; empty segments are dropped. Text with no
    `**` at all returns a single non-bold segment: [(text, False)].

    RULE: an unmatched trailing `**` (an odd number of markers) is treated as LITERAL text, not
    as an unterminated bold span — the whole input is returned as a single non-bold segment with
    the `**` characters intact. This guarantees parse_inline never drops or loses text, even on
    malformed markdown; it only ever renders more conservatively (no bold) instead of crashing or
    silently eating content.
    """
    if text.count("**") % 2 != 0:
        return [(text, False)] if text else []

    parts = text.split("**")
    segments: list[tuple[str, bool]] = []
    is_bold = False
    for part in parts:
        if part:
            segments.append((part, is_bold))
        is_bold = not is_bold
    return segments


def _add_runs(paragraph, text: str) -> None:
    """Append runs to a docx paragraph, rendering `**bold**` spans (per parse_inline) as real
    bold runs with the asterisks removed."""
    for segment, is_bold in parse_inline(text):
        run = paragraph.add_run(segment)
        run.bold = is_bold


def render_docx(cv: CvDocument, out_path: Path) -> Path:
    """Emit an ATS-safe .docx: single column, no tables/images, real bullet list items."""
    document = Document()
    section = document.sections[0]
    section.top_margin = Inches(0.35)
    section.bottom_margin = Inches(0.35)
    section.left_margin = Inches(0.35)
    section.right_margin = Inches(0.35)

    style = document.styles["Normal"]
    style.font.name = FONT_NAME
    style.font.size = Pt(DOCX_BODY_PT)
    accent = RGBColor(*ACCENT_RGB)

    def compact(paragraph, before: float = 0, after: float = 1.2, line_spacing: float = 1.0) -> None:
        paragraph.paragraph_format.space_before = Pt(before)
        paragraph.paragraph_format.space_after = Pt(after)
        paragraph.paragraph_format.line_spacing = line_spacing

    for block in cv.blocks:
        if block.kind == "h1":
            p = document.add_paragraph()
            compact(p, after=0.8)
            run = p.add_run(block.text)
            run.bold = True
            run.font.size = Pt(18)
            run.font.color.rgb = accent
        elif block.kind == "h2":
            p = document.add_paragraph()
            compact(p, before=2.0, after=0.8)
            run = p.add_run(block.text)
            run.bold = True
            run.font.size = Pt(10)
            run.font.color.rgb = accent
        elif block.kind == "h3":
            p = document.add_paragraph()
            compact(p, before=1.4, after=0.4)
            run = p.add_run(block.text)
            run.bold = True
            run.font.size = Pt(9.5)
        elif block.kind == "bullet":
            p = document.add_paragraph(style="List Bullet")
            compact(p, after=0.3)
            _add_runs(p, block.text)
        else:  # para
            p = document.add_paragraph()
            compact(p, after=0.8)
            _add_runs(p, block.text)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    document.save(str(out_path))
    return out_path


# fpdf2's core fonts (Helvetica/Arial/Calibri-equivalent) are latin-1 only — no embedded TTF
# needed, which keeps the PDF simple and ATS-safe. Typographic characters common in CVs (em/en
# dash, smart quotes, bullet glyph) fall outside latin-1, so map them to plain ASCII equivalents.
_ASCII_MAP = {
    "—": "-",   # em dash —
    "–": "-",   # en dash –
    "‘": "'",   # left single quote
    "’": "'",   # right single quote
    "“": '"',   # left double quote
    "”": '"',   # right double quote
    "•": "-",   # bullet •
    "…": "...",  # ellipsis …
}


def _to_ascii(text: str) -> str:
    """Replace common typographic Unicode characters with latin-1-safe ASCII equivalents."""
    for char, replacement in _ASCII_MAP.items():
        text = text.replace(char, replacement)
    return text


def _write_segments(
    pdf: FPDF,
    text: str,
    size: float,
    base_style: str = "",
    prefix: str = "",
    line_height: float = PDF_LINE_HEIGHT,
) -> None:
    """Write `text` to `pdf` as a sequence of inline segments (per parse_inline), rendering
    `**bold**` spans in bold, then advance to a new line. `base_style` is the fpdf font style
    ("" for regular). `prefix` (e.g. "- " for bullets) is written first as plain, non-bold text
    on the same line."""
    pdf.set_x(pdf.l_margin)
    if prefix:
        pdf.set_font(PDF_FONT, base_style, size)
        pdf.write(line_height, prefix)
    for segment, is_bold in parse_inline(text):
        pdf.set_font(PDF_FONT, "B" if is_bold else base_style, size)
        pdf.write(line_height, segment)
    pdf.ln(line_height)


def render_pdf(cv: CvDocument, out_path: Path) -> Path:
    """Emit an ATS-safe .pdf: single column, plain text, '- ' prefixed bullets. Pure-Python
    (fpdf2) — no MS Word / COM dependency, works headless without Word installed."""
    pdf = FPDF(format="A4")
    pdf.set_margins(left=4.6, top=5.4, right=4.6)
    pdf.set_auto_page_break(auto=True, margin=5.4)
    pdf.add_page()
    pdf.set_draw_color(*ACCENT_RGB)
    pdf.set_text_color(0, 0, 0)
    section_count = 0

    for block in cv.blocks:
        text = _to_ascii(block.text)
        # multi_cell(w=0, ...) fills to the right margin then leaves the cursor there, not back
        # at the left margin — reset x before every call or the next multi_cell sees ~0 width.
        pdf.set_x(pdf.l_margin)
        if block.kind == "h1":
            pdf.set_text_color(*ACCENT_RGB)
            pdf.set_font(PDF_FONT, "B", 15)
            pdf.multi_cell(0, 6.4, text)
        elif block.kind == "h2":
            section_count += 1
            if section_count == 1:
                pdf.ln(1.0)
                pdf.set_draw_color(*ACCENT_RGB)
                pdf.set_line_width(0.55)
                pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
                pdf.ln(2.0)
            else:
                pdf.ln(0.8)
            pdf.set_x(pdf.l_margin)
            pdf.set_text_color(*ACCENT_RGB)
            pdf.set_font(PDF_FONT, "B", 10.3)
            pdf.multi_cell(0, 4.8, text)
            pdf.set_draw_color(*LIGHT_RULE_RGB)
            pdf.set_line_width(0.25)
            pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
            pdf.ln(0.5)
            pdf.set_text_color(0, 0, 0)
        elif block.kind == "h3":
            pdf.set_text_color(0, 0, 0)
            pdf.set_font(PDF_FONT, "B", 9.5)
            pdf.multi_cell(0, 4.6, text)
        elif block.kind == "bullet":
            pdf.set_text_color(0, 0, 0)
            _write_segments(pdf, text, PDF_BODY_PT, prefix="- ")
        else:  # para
            pdf.set_text_color(0, 0, 0)
            _write_segments(pdf, text, PDF_BODY_PT)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(out_path))
    return out_path


def pdf_page_count(pdf_path: Path) -> int:
    """Return a cheap page count for PDFs emitted by this renderer, without extra dependencies."""
    data = pdf_path.read_bytes()
    return data.count(b"/Type /Page") - data.count(b"/Type /Pages")


def render(md_path: Path, out_dir: Path | None = None) -> tuple[Path, Path]:
    """Parse md_path and write <stem>.docx and <stem>.pdf into out_dir (default: md_path's dir).

    Returns (docx_path, pdf_path).
    """
    cv = load_cv(md_path)
    out_dir = out_dir or md_path.parent
    stem = md_path.stem
    docx_path = render_docx(cv, out_dir / f"{stem}.docx")
    pdf_path = render_pdf(cv, out_dir / f"{stem}.pdf")
    return docx_path, pdf_path


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("md_path", type=Path, help="path to cv_tailored.md")
    ap.add_argument("--out-dir", type=Path, default=None,
                    help="output directory (default: same dir as md_path)")
    args = ap.parse_args()

    docx_path, pdf_path = render(args.md_path, args.out_dir)
    print(docx_path)
    print(pdf_path)


if __name__ == "__main__":
    main()
