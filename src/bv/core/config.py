from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def load_yaml(path: str | Path) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return data


def load_settings(path: str | Path | None = None) -> dict[str, Any]:
    if path is None:
        path = _repo_root() / "config" / "settings.yaml"
    return load_yaml(path)


def load_checklist(path: str | Path | None = None) -> dict[str, Any]:
    if path is None:
        path = _repo_root() / "config" / "checklist.yaml"
    return load_yaml(path)
