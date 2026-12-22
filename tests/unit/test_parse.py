from __future__ import annotations

from pathlib import Path
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from bv.parse.docling_parser import parse_file
from bv.core.errors import ParseError


def create_test_pdf(path: str | Path, text: str = "Test document text") -> Path:
    path = Path(path)
    c = canvas.Canvas(str(path), pagesize=letter)
    c.drawString(100, 750, text)
    c.save()
    return path


def test_parse_file_pdf(tmp_path):
    pdf_path = tmp_path / "sample.pdf"
    create_test_pdf(pdf_path, "Lotus Bella Trade License No 123456")

    parsed = parse_file(pdf_path, cache_dir=tmp_path / ".cache")
    assert "Lotus Bella" in parsed.markdown
    assert len(parsed.spans) > 0
    assert parsed.spans[0]["page"] == 1

    # Test cache hit
    parsed_cached = parse_file(pdf_path, cache_dir=tmp_path / ".cache")
    assert parsed_cached.markdown == parsed.markdown


def test_parse_file_not_found(tmp_path):
    import pytest
    with pytest.raises(ParseError, match="not found"):
        parse_file(tmp_path / "missing.pdf")
