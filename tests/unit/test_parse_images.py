import pytest
from pathlib import Path
from PIL import Image
from bv.parse.ocr import parse_image_file
from bv.core.errors import ParseError

def test_parse_image_file(tmp_path):
    img_path = tmp_path / "id_card.png"
    img = Image.new("RGB", (300, 100), color="white")
    img.save(img_path)

    parsed = parse_image_file(img_path, cache_dir=tmp_path / ".cache")
    assert parsed.path == str(img_path)
    assert isinstance(parsed.markdown, str)

def test_parse_image_not_found(tmp_path):
    with pytest.raises(ParseError, match="not found"):
        parse_image_file(tmp_path / "missing.png")
