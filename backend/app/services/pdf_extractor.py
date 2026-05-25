from __future__ import annotations

from dataclasses import dataclass

import fitz  # PyMuPDF


@dataclass(frozen=True)
class TextSpan:
    """One styled text run from PyMuPDF get_text('dict') (reading order)."""

    text: str
    font: str
    size: float
    flags: int
    color: int
    line: int = 1


@dataclass(frozen=True)
class PageText:
    page: int
    text: str


@dataclass(frozen=True)
class PageSpans:
    page: int
    spans: list[TextSpan]


class PdfExtractor:
    def extract_page_text(self, pdf_path: str) -> list[PageText]:
        try:
            doc = fitz.open(pdf_path)
        except Exception as e:  # PyMuPDF raises generic RuntimeError-like exceptions
            raise ValueError("Invalid or unreadable PDF") from e

        pages: list[PageText] = []
        try:
            for i in range(doc.page_count):
                page = doc.load_page(i)
                text = page.get_text("text") or ""
                pages.append(PageText(page=i + 1, text=text))
        finally:
            doc.close()

        return pages

    def extract_page_spans(self, pdf_path: str) -> list[PageSpans]:
        """Extract text runs with font metadata per page (PyMuPDF dict mode)."""
        try:
            doc = fitz.open(pdf_path)
        except Exception as e:
            raise ValueError("Invalid or unreadable PDF") from e

        out: list[PageSpans] = []
        try:
            for i in range(doc.page_count):
                page = doc.load_page(i)
                spans: list[TextSpan] = []
                td = page.get_text("dict") or {}
                line_no = 0
                for block in td.get("blocks") or ():
                    if block.get("type") != 0:
                        continue
                    for line in block.get("lines") or ():
                        line_no += 1
                        for span in line.get("spans") or ():
                            raw = span.get("text") or ""
                            if not raw:
                                continue
                            spans.append(
                                TextSpan(
                                    text=raw,
                                    font=str(span.get("font") or ""),
                                    size=float(span.get("size") or 0.0),
                                    flags=int(span.get("flags") or 0),
                                    color=int(span.get("color") or 0),
                                    line=line_no,
                                )
                            )
                out.append(PageSpans(page=i + 1, spans=spans))
        finally:
            doc.close()

        return out
