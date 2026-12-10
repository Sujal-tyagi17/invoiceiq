"""Text extraction from machine-readable PDFs using PyMuPDF.

Words are regrouped into visual lines (by vertical position) so that table rows
come out as one line regardless of the order the PDF producer wrote them in."""
from __future__ import annotations

from dataclasses import dataclass

import pymupdf


@dataclass
class PdfText:
    text: str
    page_count: int
    char_count: int


def _page_lines(page: "pymupdf.Page") -> list[str]:
    words = page.get_text("words")  # x0, y0, x1, y1, word, block, line, word_no
    if not words:
        return []
    words.sort(key=lambda w: ((w[1] + w[3]) / 2, w[0]))
    lines: list[list[tuple]] = []
    current: list[tuple] = []
    current_y: float | None = None
    for w in words:
        mid = (w[1] + w[3]) / 2
        if current_y is None or abs(mid - current_y) <= 3.0:
            current.append(w)
            current_y = mid if current_y is None else (current_y + mid) / 2
        else:
            lines.append(current)
            current, current_y = [w], mid
    if current:
        lines.append(current)

    out = []
    for line in lines:
        line.sort(key=lambda w: w[0])
        parts: list[str] = []
        prev_x1 = None
        for w in line:
            # Large horizontal gaps become double spaces (column separators).
            if prev_x1 is not None and w[0] - prev_x1 > 12:
                parts.append("  ")
            elif prev_x1 is not None:
                parts.append(" ")
            parts.append(w[4])
            prev_x1 = w[2]
        out.append("".join(parts).strip())
    return out


def extract_text(path: str) -> PdfText:
    with pymupdf.open(path) as doc:
        all_lines: list[str] = []
        for page in doc:
            all_lines.extend(_page_lines(page))
        text = "\n".join(all_lines)
        return PdfText(text=text, page_count=doc.page_count, char_count=len(text.replace(" ", "").replace("\n", "")))
