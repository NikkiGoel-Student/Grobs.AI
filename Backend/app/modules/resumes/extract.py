"""
File -> lines of text in reading order, with the layout hints the parser needs (R1.2).

PDF: pdfplumber words with coordinates; two-column pages are detected by section headings on both
sides of an empty vertical gutter. DOCX: paragraphs and tables in document order. OCR only when a
PDF has no text layer and Tesseract is installed (D-008: no PyMuPDF).
"""
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from statistics import median
from typing import List, Optional

from app.modules.resumes.vocabulary import heading_key

MAX_PAGES = 15
BULLETS = "•◦▪▫●○■□‣⁃∙·➢➤►✓✔❖*"
_BULLET = re.compile(rf"^\s*(?:[{re.escape(BULLETS)}]|[-–—](?=\s)|\(cid:\d+\)(?=\s)|[\ue000-\uf8ff](?=\s|$))\s*")
_JUNK = re.compile(r"\(cid:\d+\)|[\ue000-\uf8ff\u200b-\u200f\ufeff\u00ad]")


class ExtractionError(Exception):
    """The file cannot be turned into text; the message is shown to the user."""


@dataclass
class Line:
    text: str                    # cells that are far apart on the same row are separated by a tab
    x0: float = 0.0
    top: float = 0.0
    size: float = 0.0
    bold: bool = False
    bullet: bool = False
    heading: Optional[str] = None
    new_column: bool = False     # first line of a column: the previous column's section ends here


@dataclass
class Extracted:
    lines: List[Line]
    links: List[str] = field(default_factory=list)   # hyperlink targets behind the text
    pages: int = 1
    columns: int = 1
    ocr: bool = False

    @property
    def text(self) -> str:
        return "\n".join(l.text.replace("\t", "   ") for l in self.lines)


def extract(path) -> Extracted:
    path = Path(path)
    if path.suffix.lower() == ".docx":
        result = _docx(path)
    else:
        result = _pdf(path)
    if sum(len(l.text) for l in result.lines) < 30:
        raise ExtractionError("No readable text was found in this file.")
    return result


def _clean(text: str) -> str:
    return re.sub(r"[ \u00a0]+", " ", _JUNK.sub("", text)).strip()


def _mark(line: Line) -> Optional[Line]:
    """Normalise bullets and icon glyphs; None when nothing readable is left."""
    m = _BULLET.match(line.text)
    if m:
        rest = line.text[m.end():]
        # an icon in front of a contact detail is not a list bullet, but both are dropped the same way
        line.bullet, line.text = True, rest
    line.text = "\t".join(c for c in (_clean(c) for c in line.text.split("\t")) if c)
    if not line.text:
        return None
    if not line.bullet:
        line.heading = heading_key(line.text)
    return line


# ---------------------------------------------------------------- PDF

def _pdf(path: Path) -> Extracted:
    import pdfplumber
    from pdfminer.pdfdocument import PDFPasswordIncorrect

    try:
        with pdfplumber.open(str(path)) as pdf:
            if len(pdf.pages) > MAX_PAGES:
                raise ExtractionError(f"This file has {len(pdf.pages)} pages; resumes can have up to {MAX_PAGES}.")
            lines, links, columns = [], [], 1
            for page in pdf.pages:
                page = page.dedupe_chars(tolerance=1)
                page_lines, cols = _page_lines(page)
                lines += page_lines
                columns = max(columns, cols)
                links += [h["uri"] for h in page.hyperlinks if h.get("uri")]
            pages = len(pdf.pages)
    except ExtractionError:
        raise
    except Exception as exc:
        if isinstance(exc, PDFPasswordIncorrect) or "password" in repr(exc).lower():
            raise ExtractionError("This PDF is password protected. Remove the password and upload it again.")
        raise ExtractionError("This PDF could not be read. It may be damaged; try exporting it again.")
    if sum(len(l.text) for l in lines) < 30:
        return _ocr(path)
    return Extracted(lines, list(dict.fromkeys(links)), pages, columns)


def _page_lines(page):
    words = page.extract_words(x_tolerance_ratio=0.18, y_tolerance=2, keep_blank_chars=False,
                               use_text_flow=False, extra_attrs=["size", "fontname"])
    if not words:
        return [], 1
    segments = _segments(words)
    gutter, body_top = _gutter(segments, page.width)
    if gutter is None:
        return _join_rows(segments), 1
    head = [s for s in segments if s.top < body_top]
    left = [s for s in segments if s.top >= body_top and s.x0 < gutter]
    right = [s for s in segments if s.top >= body_top and s.x0 >= gutter]
    out = _join_rows(head)
    for col in (left, right):
        rows = _join_rows(col)
        if rows:
            rows[0].new_column = True
        out += rows
    return out, 2


def _segments(words) -> List[Line]:
    """Words on one baseline, cut where the horizontal gap is too wide to be a space."""
    words = sorted(words, key=lambda w: (w["bottom"], w["x0"]))
    rows, row = [], []
    for w in words:
        if row and abs(w["bottom"] - row[0]["bottom"]) > max(2.5, 0.3 * row[0]["size"]):
            rows.append(row)
            row = []
        row.append(w)
    rows.append(row)
    out = []
    for row in rows:
        row.sort(key=lambda w: w["x0"])
        seg = [row[0]]
        for w in row[1:]:
            gap = w["x0"] - seg[-1]["x1"]
            only_bullet = len(seg) == 1 and (_BULLET.match(seg[0]["text"] + " ") and len(seg[0]["text"]) <= 9)
            if gap > max(1.1 * w["size"], 9) and not (only_bullet and gap < 3 * w["size"]):
                out.append(_segment(seg))
                seg = []
            seg.append(w)
        out.append(_segment(seg))
    return out


def _segment(ws) -> Line:
    line = Line(" ".join(w["text"] for w in ws), x0=ws[0]["x0"], top=ws[0]["top"],
                size=round(median(w["size"] for w in ws), 1),
                bold=sum("bold" in w["fontname"].lower() or "black" in w["fontname"].lower() for w in ws) > len(ws) / 2)
    line.x1 = ws[-1]["x1"]
    line.bottom = median(w["bottom"] for w in ws)
    return line


def _gutter(segments: List[Line], width: float):
    """x of the empty strip between two columns and the y where the columns start, or (None, 0)."""
    heads = [s for s in segments if heading_key(_clean(s.text))]
    if len(heads) < 3:
        return None, 0
    best = None
    for right_x in sorted({round(h.x0, 1) for h in heads}):
        if not 0.2 * width < right_x < 0.85 * width:
            continue
        x = right_x - 2
        right_heads = [h for h in heads if h.x0 >= x]
        left_heads = [h for h in heads if h.x1 <= x]
        if not left_heads or not right_heads:
            continue
        top = min(h.top for h in left_heads + right_heads) - 2
        # a name above the first heading of its own column (sidebar layouts) still belongs to the column
        crossing = [s for s in segments if s.top >= top and s.x0 < x < s.x1]
        if len(crossing) > 1:
            lower = max(s.top for s in crossing)
            top = lower + 1
            if not any(h.top >= top for h in left_heads) or not any(h.top >= top for h in right_heads):
                continue
        body = [s for s in segments if s.top >= top]
        n_left = sum(s.x1 <= x for s in body)
        n_right = sum(s.x0 >= x for s in body)
        if min(n_left, n_right) < 4:
            continue
        if best is None or min(n_left, n_right) > best[0]:
            above = [s for s in segments if s.top < top]
            if above and not any(s.x0 < x < s.x1 for s in above) and any(s.x0 >= x - 4 for s in above):
                top = min(s.top for s in above) - 1
            best = (min(n_left, n_right), x, top)
    return (best[1], best[2]) if best else (None, 0)


def _join_rows(segments: List[Line]) -> List[Line]:
    rows: List[List[Line]] = []
    for s in sorted(segments, key=lambda s: (s.bottom, s.x0)):
        if rows and abs(rows[-1][0].bottom - s.bottom) <= max(2.5, 0.3 * s.size):
            rows[-1].append(s)
        else:
            rows.append([s])
    out = []
    for row in rows:
        row.sort(key=lambda s: s.x0)
        first = row[0]
        merged = _mark(Line("\t".join(s.text for s in row), first.x0, first.top, max(s.size for s in row), first.bold or any(s.bold for s in row)))
        if merged:
            out.append(merged)
    return out


def _ocr(path: Path) -> Extracted:
    if not shutil.which("tesseract"):
        raise ExtractionError("This PDF is a scanned image without text, and text recognition is not available here. "
                              "Upload a PDF exported from your editor, or a DOCX file.")
    import pypdfium2
    import pytesseract

    doc = pypdfium2.PdfDocument(str(path))
    lines: List[Line] = []
    for i in range(min(len(doc), 5)):
        data = pytesseract.image_to_data(doc[i].render(scale=3).to_pil(), output_type=pytesseract.Output.DICT, timeout=60)
        rows = {}
        for n, text in enumerate(data["text"]):
            if text.strip():
                rows.setdefault((data["block_num"][n], data["par_num"][n], data["line_num"][n]), []).append(n)
        for idx in rows.values():
            line = _mark(Line(" ".join(data["text"][n] for n in idx), float(data["left"][idx[0]]) / 3,
                              float(data["top"][idx[0]]) / 3, float(max(data["height"][n] for n in idx)) / 3))
            if line:
                lines.append(line)
    return Extracted(lines, [], len(doc), 1, ocr=True)


# ---------------------------------------------------------------- DOCX

def _docx(path: Path) -> Extracted:
    from docx import Document
    from docx.oxml.ns import qn
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    try:
        doc = Document(str(path))
    except Exception:
        raise ExtractionError("This DOCX file could not be read. Save it again from your editor and retry.")

    lines: List[Line] = []

    def add_par(p):
        style = (p.style.name or "").lower() if p.style is not None else ""
        for part in p.text.split("\n"):
            runs = [r for r in p.runs if r.text.strip()]
            size = next((r.font.size.pt for r in runs if r.font.size), None) or (24 if style == "title" else 14 if "heading" in style else 11)
            line = _mark(Line(re.sub(r"\t+", "\t", part), 0, float(len(lines)), size, bool(runs) and all(r.bold for r in runs)))
            if line:
                line.bullet = line.bullet or "list" in style or p._p.find(f"{qn('w:pPr')}/{qn('w:numPr')}") is not None
                line.heading = None if line.bullet else line.heading
                lines.append(line)

    def add_table(t):
        for row in t.rows:
            cells, seen = [], set()
            for c in row.cells:
                if id(c._tc) not in seen:
                    seen.add(id(c._tc))
                    cells.append(c)
            if any(len([p for p in c.paragraphs if p.text.strip()]) > 2 or c.tables for c in cells):
                for c in cells:          # layout table: each cell is a column
                    start = len(lines)
                    walk(c._tc, c)
                    if len(lines) > start:
                        lines[start].new_column = True
            else:
                text = "\t".join(" ".join(c.text.split()) for c in cells if c.text.strip())
                line = _mark(Line(text, 0, float(len(lines)), 11, False))
                if line:
                    lines.append(line)

    def walk(element, parent):
        for child in element.iterchildren():
            if child.tag == qn("w:p"):
                add_par(Paragraph(child, parent))
            elif child.tag == qn("w:tbl"):
                add_table(Table(child, parent))

    for section in doc.sections[:1]:
        for p in section.header.paragraphs:
            add_par(p)
    walk(doc.element.body, doc)
    links = [r.target_ref for r in doc.part.rels.values() if r.reltype.endswith("/hyperlink") and r.is_external]
    return Extracted(lines, links, 1, 1)
