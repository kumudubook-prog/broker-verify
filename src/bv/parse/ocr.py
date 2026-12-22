from __future__ import annotations

import json
from pathlib import Path
from PIL import Image

from docling.document_converter import DocumentConverter, ImageFormatOption
from docling.datamodel.pipeline_options import PdfPipelineOptions as ImagePipelineOptions
from docling.datamodel.base_models import InputFormat

from bv.core.errors import ParseError
from bv.core.models import ParsedDoc
from bv.parse.docling_parser import _compute_sha256


def parse_image_file(path: str | Path, cache_dir: str | Path | None = None) -> ParsedDoc:
    """Parse an image file (JPG, PNG) using Docling, returning a ParsedDoc."""
    path = Path(path)
    if not path.exists():
        raise ParseError(f"Image file not found: {path}")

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
            pass

    pipeline_options = ImagePipelineOptions()
    pipeline_options.do_ocr = True

    converter = DocumentConverter(
        format_options={
            InputFormat.IMAGE: ImageFormatOption(pipeline_options=pipeline_options),
        }
    )

    try:
        conv_result = converter.convert(str(path))
        doc = conv_result.document
    except Exception as e:
        raise ParseError(f"Failed to parse image {path} with Docling: {e}") from e

    markdown = doc.export_to_markdown()
    spans = []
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

    parsed_doc = ParsedDoc(
        path=str(path),
        markdown=markdown,
        spans=spans,
        pages=[{"page_no": 1, "texts": [s["text"] for s in spans]}],
        page_images=[str(path)],
        low_confidence_pages=[],
    )

    try:
        cache_file.write_text(parsed_doc.model_dump_json(), encoding="utf-8")
    except Exception:
        pass

    return parsed_doc
