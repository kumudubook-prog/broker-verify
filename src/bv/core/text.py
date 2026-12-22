"""Text helpers for parsed documents.

Docling puts OCR'd text in ``ParsedDoc.spans`` for scanned pages while
``markdown`` only contains ``<!-- image -->`` markers.  All consumers
(verification, classification, extraction) must therefore look at both.
"""
from __future__ import annotations

import re
from typing import Iterable

from bv.core.models import ParsedDoc

_IMAGE_MARKER = re.compile(r"<!--\s*image\s*-->", re.IGNORECASE)


def clean_markdown(markdown: str | None) -> str:
    """Return markdown without Docling's image placeholders."""
    if not markdown:
        return ""
    return _IMAGE_MARKER.sub("", markdown).strip()


def iter_spans(doc: ParsedDoc) -> Iterable[tuple[str, int | None]]:
    """Yield ``(text, page)`` pairs from the document's OCR spans."""
    for span in doc.spans or []:
        if isinstance(span, dict):
            text = str(span.get("text") or "").strip()
            page = span.get("page", 1)
        else:
            text = str(getattr(span, "text", "") or "").strip()
            page = getattr(span, "page", 1)
        if text:
            yield text, page


def doc_text(doc: ParsedDoc) -> str:
    """All readable text of a document, markdown *and* OCR spans."""
    parts: list[str] = []
    md = clean_markdown(doc.markdown)
    if md:
        parts.append(md)
    # Keep every span: a repeated value (e.g. the same number under two
    # different labels) carries real meaning for field extraction.
    for text, _page in iter_spans(doc):
        parts.append(text)
    return "\n".join(parts)


def doc_pages(doc: ParsedDoc) -> dict[int, str]:
    """Map page numbers to their text (markdown is attached to page 1)."""
    pages: dict[int, list[str]] = {}
    md = clean_markdown(doc.markdown)
    if md:
        pages.setdefault(1, []).append(md)
    for text, page in iter_spans(doc):
        p = int(page or 1)
        pages.setdefault(p, []).append(text)
    # Pages declared in ParsedDoc.pages but with no markdown/spans still exist.
    for page in getattr(doc, "pages", None) or []:
        if isinstance(page, dict):
            p = int(page.get("page_no") or 1)
        else:
            p = int(getattr(page, "page_no", 1) or 1)
        pages.setdefault(p, [])
    return {p: "\n".join(texts) for p, texts in pages.items()}


def flat_text(text: str) -> str:
    """Whitespace-normalised text, useful for label/value regexes."""
    return re.sub(r"\s+", " ", text.replace("|", " ")).strip()
