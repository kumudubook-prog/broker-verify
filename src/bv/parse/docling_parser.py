from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from docling.document_converter import DocumentConverter, PdfFormatOption
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.datamodel.base_models import InputFormat

from bv.core.config import load_settings
from bv.core.errors import ParseError
from bv.core.models import ParsedDoc


def _compute_sha256(path: Path) -> str:
    sha256_hash = hashlib.sha256()
    with open(path, "rb") as f:
        for byte_block in iter(lambda: f.read(4096), b""):
            sha256_hash.update(byte_block)
    return sha256_hash.hexdigest()


def parse_file(path: str | Path, cache_dir: str | Path | None = None) -> ParsedDoc:
    """Parse a PDF or image file using Docling with OCR, returning a ParsedDoc.

    Results are cached in cache_dir (default .cache/) keyed by file SHA-256.
    """
    path = Path(path)
    if not path.exists():
        raise ParseError(f"File not found: {path}")

    if cache_dir is None:
        cache_dir = Path.cwd() / ".cache"
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)

    file_hash = _compute_sha256(path)
    cache_file = cache_dir / f"{file_hash}.json"

    if cache_file.exists():
        try:
            cached_data = json.loads(cache_file.read_text(encoding="utf-8"))
            return ParsedDoc(**cached_data)
        except Exception:
            # If cache is corrupt, reparse
            pass

    # Configure Docling pipeline
    settings = load_settings()
    ocr_settings = settings.get("ocr", {})

    pipeline_options = PdfPipelineOptions()
    pipeline_options.do_ocr = True
    pipeline_options.do_table_structure = True

    # Set OCR engine / languages if supported by installed docling version
    # Docling uses rapidocr by default when configured

    converter = DocumentConverter(
        format_options={
            InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options),
        }
    )

    try:
        conv_result = converter.convert(str(path))
        doc = conv_result.document
    except Exception as e:
        raise ParseError(f"Failed to parse file {path} with Docling: {e}") from e

    markdown = doc.export_to_markdown()

    spans: list[dict[str, Any]] = []
    pages: list[dict[str, Any]] = {}

    # Extract text items / spans with page and bbox if available
    if hasattr(doc, "texts"):
        for t in doc.texts:
            page_no = 1
            bbox = None
            if hasattr(t, "prov") and t.prov:
                prov = t.prov[0]
                page_no = getattr(prov, "page_no", 1)
                if hasattr(prov, "bbox"):
                    b = prov.bbox
                    bbox = (float(b.l), float(b.t), float(b.r), float(b.b))

            spans.append({
                "text": t.text,
                "page": page_no,
                "bbox": bbox,
            })

    # Group by page
    page_map: dict[int, list[str]] = {}
    for span in spans:
        p = span["page"]
        page_map.setdefault(p, []).append(span["text"])

    pages_list = [
        {"page_no": p, "texts": texts} for p, texts in sorted(page_map.items())
    ]

    parsed_doc = ParsedDoc(
        path=str(path),
        markdown=markdown,
        spans=spans,
        pages=pages_list,
        page_images=[],
        low_confidence_pages=[],
    )

    # Save to cache
    try:
        cache_file.write_text(parsed_doc.model_dump_json(), encoding="utf-8")
    except Exception:
        pass

    return parsed_doc
