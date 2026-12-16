"""PDF input (pypdf) and ATS-friendly PDF output (reportlab).

Both libraries are only imported when a PDF is actually read or written, so the
rest of the tool keeps working without them.
"""

from __future__ import annotations

import re
from pathlib import Path


class PDFError(RuntimeError):
    pass


def read_pdf_text(path: str | Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as e:
        raise PDFError("Reading PDFs needs pypdf: pip install pypdf") from e
    try:
        reader = PdfReader(str(path))
        pages = [(page.extract_text() or "") for page in reader.pages]
    except Exception as e:  # pypdf raises several error types
        raise PDFError(f"Could not read PDF '{path}': {e}") from e
    text = "\n\n".join(p.strip() for p in pages if p.strip())
    if not text.strip():
        raise PDFError(
            f"No selectable text found in '{path}'. It may be a scanned image; "
            "ATS systems cannot read those either. Export a text-based PDF instead."
        )
    return text


def _inline(text: str) -> str:
    """Escape XML and convert **bold** / *italic* to reportlab markup."""
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)", r"<i>\1</i>", text)
    return text


def write_pdf(markdown_text: str, path: str | Path, title: str = "Resume",
              author: str = "") -> None:
    """Render simple Markdown (headings, bullets, paragraphs) as a one-column,
    text-based PDF that ATS parsers can read."""
    try:
        from reportlab.lib.enums import TA_LEFT
        from reportlab.lib.pagesizes import LETTER
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.units import inch
        from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer
    except ImportError as e:
        raise PDFError("Writing PDFs needs reportlab: pip install reportlab") from e

    base = ParagraphStyle("base", fontName="Helvetica", fontSize=10, leading=13.5,
                          alignment=TA_LEFT, spaceAfter=3)
    h1 = ParagraphStyle("h1", parent=base, fontName="Helvetica-Bold", fontSize=18,
                        leading=22, spaceAfter=4)
    h2 = ParagraphStyle("h2", parent=base, fontName="Helvetica-Bold", fontSize=12,
                        leading=15, spaceBefore=10, spaceAfter=4)
    h3 = ParagraphStyle("h3", parent=base, fontName="Helvetica-Bold", fontSize=10.5,
                        leading=14, spaceBefore=6, spaceAfter=2)
    bullet = ParagraphStyle("bullet", parent=base, spaceAfter=1)

    story: list = []
    bullets: list = []

    def flush_bullets():
        if bullets:
            story.append(ListFlowable(
                [ListItem(Paragraph(_inline(b), bullet), leftIndent=14) for b in bullets],
                bulletType="bullet", start="•", leftIndent=14, bulletFontSize=9,
            ))
            bullets.clear()

    for raw in markdown_text.splitlines():
        line = raw.rstrip()
        stripped = line.strip()
        m_bullet = re.match(r"^[-*•]\s+(.*)$", stripped)
        if m_bullet:
            bullets.append(m_bullet.group(1))
            continue
        flush_bullets()
        if not stripped:
            story.append(Spacer(1, 3))
        elif stripped.startswith("### "):
            story.append(Paragraph(_inline(stripped[4:]), h3))
        elif stripped.startswith("## "):
            story.append(Paragraph(_inline(stripped[3:]), h2))
        elif stripped.startswith("# "):
            story.append(Paragraph(_inline(stripped[2:]), h1))
        elif re.fullmatch(r"[-_*]{3,}", stripped):
            continue
        else:
            story.append(Paragraph(_inline(stripped), base))
    flush_bullets()

    doc = SimpleDocTemplate(
        str(path), pagesize=LETTER, title=title, author=author,
        leftMargin=0.8 * inch, rightMargin=0.8 * inch,
        topMargin=0.7 * inch, bottomMargin=0.7 * inch,
    )
    doc.build(story)
