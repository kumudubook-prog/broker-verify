from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
from pydantic import ValidationError

from bv.core.config import load_settings
from bv.core.errors import IntakeError
from bv.core.models import OdooAgency


def load_odoo_table(
    path: str | Path,
    case_row: int = 0,
    field_mapping: dict[str, str] | None = None,
) -> OdooAgency:
    """Load an OdooAgency from an Excel (.xlsx/.xls) or CSV file.

    Uses field_mapping (from settings.yaml by default) to map export column names to OdooAgency attributes.
    Unmapped or unknown columns are ignored.
    """
    path = Path(path)
    if not path.exists():
        raise IntakeError(f"Odoo export file not found: {path}")

    if field_mapping is None:
        settings = load_settings()
        field_mapping = settings.get("odoo_fields", {})

    suffix = path.suffix.lower()
    try:
        if suffix in (".xlsx", ".xls"):
            df = pd.read_excel(path)
        elif suffix == ".csv":
            df = pd.read_csv(path)
        else:
            raise IntakeError(f"Unsupported export file format: {suffix}")
    except Exception as e:
        if isinstance(e, IntakeError):
            raise
        raise IntakeError(f"Failed to read file {path}: {e}") from e

    if df.empty:
        raise IntakeError(f"Export file is empty: {path}")

    if case_row < 0 or case_row >= len(df):
        raise IntakeError(f"Row index {case_row} out of range (0 to {len(df) - 1})")

    row_data = df.iloc[case_row].to_dict()

    agency_kwargs: dict[str, Any] = {}
    for col_name, val in row_data.items():
        if pd.isna(val):
            val = None
        col_str = str(col_name).strip()
        target_field = field_mapping.get(col_str)
        if target_field and target_field in OdooAgency.model_fields:
            if isinstance(val, (int, float)) and val is not None:
                val = str(val)
            agency_kwargs[target_field] = val

    try:
        return OdooAgency(**agency_kwargs)
    except ValidationError as e:
        raise IntakeError(f"Invalid data in Odoo export row {case_row}: {e}") from e
