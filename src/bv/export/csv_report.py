"""Tabular exports (CSV / Excel) that mirror the PDF report's comparison table.

The table has the same five columns as the PDF report's field-comparison table:
    Field | Data in Odoo System | Verified Data | Source Document | Status
"""
from __future__ import annotations

import io
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from bv.core.models import Finding, OdooAgency, ParsedDoc
from bv.export.pdf_report import build_verified_maps


# Column widths matching the PDF report
COLUMN_FIELDS = [
    "Field", "Data in Odoo System", "Verified Data", "Source Document", "Status"
]


# Table field order - matches PDF report sections exactly
TABLE_FIELDS: List[tuple[str, str]] = [
    # COMPANY & CONTACT DETAILS
    ("Full Name", "full_name"),
    ("Address", "address"),
    ("Emirate", "emirate"),
    ("VAT", "vat"),
    # LICENSING & RERA REGISTRATION
    ("Trade License No", "trade_license_no"),
    ("Trade License Expiry", "trade_license_expiry"),
    ("BRN No", "brn_no"),
    ("BRN Expiry", "brn_expiry"),
    ("RERA No", "rera_no"),
    ("RERA Expiry", "rera_expiry"),
    # AUTHORIZED SIGNATORY
    ("Authorized Person", "authorized_person"),
    ("Position", "position"),
    # BANK ACCOUNT INFORMATION
    ("Bank Name", "bank_name"),
    ("Bank Account Name", "bank_account_name"),
    ("Bank Account No", "bank_account_no"),
    ("IBAN", "iban"),
    ("Bank Branch", "bank_branch"),
    ("SWIFT", "swift"),
]


def _format_agency_value(field: str, agency: OdooAgency) -> str:
    """Extract and format a value from an OdooAgency instance."""
    val = getattr(agency, field, None)
    if val is None:
        return ""
    if isinstance(val, date):
        return val.strftime("%d/%m/%Y")
    return str(val)


def _status(odoo_val: str, verified_val: str) -> str:
    """Determine status based on comparison of Odoo value vs verified value."""
    odoo_norm = (odoo_val or "").strip().lower()
    verified_norm = (verified_val or "").strip().lower()
    if not odoo_norm and not verified_norm:
        return "N/A"
    if not odoo_norm:
        return "MISSING IN ODOO"
    if not verified_norm:
        return "MISSING IN DOCS"
    if odoo_norm == verified_norm:
        return "MATCH"
    return "MISMATCH"


def build_verification_table(
    agency: OdooAgency,
    findings: Optional[List[Finding]] = None,
    docs: Optional[List[ParsedDoc]] = None,
    extraction: Optional[Dict[str, Any]] = None,
) -> pd.DataFrame:
    """Build the field-comparison table as a DataFrame.

    Returns a DataFrame with columns:
        Field | Data in Odoo System | Verified Data | Source Document | Status
    """
    findings = findings or []
    docs = docs or []
    verified_map, source_map = build_verified_maps(docs, findings, extraction)

    rows: List[Dict[str, str]] = []
    for label, field in TABLE_FIELDS:
        odoo_val = _format_agency_value(field, agency)
        verified_val = verified_map.get(field, "")
        rows.append({
            "Field": label,
            "Data in Odoo System": odoo_val,
            "Verified Data": verified_val,
            "Source Document": source_map.get(field, ""),
            "Status": _status(odoo_val, verified_val),
        })
    return pd.DataFrame(rows, columns=COLUMN_FIELDS)


def export_to_csv(
    agency: OdooAgency,
    findings: Optional[List[Finding]] = None,
    docs: Optional[List[ParsedDoc]] = None,
    extraction: Optional[Dict[str, Any]] = None,
    output_path: str | Path = "verification_report.csv",
) -> Path:
    """Export verification table to CSV matching the Excel sheet format."""
    df = build_verification_table(agency, findings, docs, extraction)
    output_path = Path(output_path)
    df.to_csv(output_path, index=False, encoding="utf-8-sig")
    return output_path


def export_to_excel(
    agency: OdooAgency,
    findings: Optional[List[Finding]] = None,
    docs: Optional[List[ParsedDoc]] = None,
    extraction: Optional[Dict[str, Any]] = None,
    output_path: str | Path = "verification_report.xlsx",
) -> Path:
    """Export verification table to Excel (.xlsx) matching the Excel sheet format."""
    df = build_verification_table(agency, findings, docs, extraction)
    output_path = Path(output_path)
    df.to_excel(output_path, index=False, sheet_name="Verification Table")
    return output_path


def table_to_csv_bytes(
    agency: OdooAgency,
    findings: Optional[List[Finding]] = None,
    docs: Optional[List[ParsedDoc]] = None,
    extraction: Optional[Dict[str, Any]] = None,
) -> bytes:
    """Return the comparison table as CSV bytes for HTTP download."""
    df = build_verification_table(agency, findings, docs, extraction)
    return df.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")


def table_to_excel_bytes(
    agency: OdooAgency,
    findings: Optional[List[Finding]] = None,
    docs: Optional[List[ParsedDoc]] = None,
    extraction: Optional[Dict[str, Any]] = None,
) -> bytes:
    """Return the comparison table as .xlsx bytes for HTTP download."""
    df = build_verification_table(agency, findings, docs, extraction)
    buf = io.BytesIO()
    df.to_excel(buf, index=False, sheet_name="Verification Table")
    return buf.getvalue()