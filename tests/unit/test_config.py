import pytest
from pathlib import Path
from bv.core.config import load_settings, load_checklist

def test_load_settings(tmp_path):
    settings_file = tmp_path / "settings.yaml"
    settings_file.write_text("test: value", encoding="utf-8")
    data = load_settings(settings_file)
    assert data["test"] == "value"

def test_load_checklist(tmp_path):
    checklist_file = tmp_path / "checklist.yaml"
    checklist_file.write_text("version: 1", encoding="utf-8")
    data = load_checklist(checklist_file)
    assert data["version"] == 1
