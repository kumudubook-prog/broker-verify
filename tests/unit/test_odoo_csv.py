import pytest
import pandas as pd
from pathlib import Path
from bv.intake.odoo_csv import load_odoo_table
from bv.core.errors import IntakeError

CUSTOM_MAPPING = {
    "Company Name": "full_name",
    "Trade/Company License No": "trade_license_no",
    "License Expiry": "trade_license_expiry",
    "IBAN Number": "iban",
}

def test_load_odoo_table_csv(tmp_path):
    csv_file = tmp_path / "odoo_export.csv"
    csv_file.write_text(
        "Company Name,Trade/Company License No,License Expiry,IBAN Number,Ignored Col\n"
        "Lotus Bella Real Estate,123456,31/12/2025,AE070331234567890123456,Some Value\n",
        encoding="utf-8"
    )

    agency = load_odoo_table(csv_file, field_mapping=CUSTOM_MAPPING)
    assert agency.full_name == "Lotus Bella Real Estate"
    assert agency.trade_license_no == "123456"
    assert str(agency.trade_license_expiry) == "2025-12-31"
    assert agency.iban == "AE070331234567890123456"

def test_load_odoo_table_xlsx(tmp_path):
    xlsx_file = tmp_path / "odoo_export.xlsx"
    df = pd.DataFrame([{
        "Company Name": "Palmera Agency",
        "Trade/Company License No": 987654,
        "License Expiry": "15/10/2026",
    }])
    df.to_excel(xlsx_file, index=False)

    agency = load_odoo_table(xlsx_file, field_mapping=CUSTOM_MAPPING)
    assert agency.full_name == "Palmera Agency"
    assert agency.trade_license_no == "987654"
    assert str(agency.trade_license_expiry) == "2026-10-15"

def test_load_odoo_table_missing_file(tmp_path):
    with pytest.raises(IntakeError, match="not found"):
        load_odoo_table(tmp_path / "missing.csv", field_mapping=CUSTOM_MAPPING)

def test_load_odoo_table_out_of_range(tmp_path):
    csv_file = tmp_path / "odoo_export.csv"
    csv_file.write_text("Company Name\nTest Agency\n", encoding="utf-8")
    with pytest.raises(IntakeError, match="out of range"):
        load_odoo_table(csv_file, case_row=5, field_mapping=CUSTOM_MAPPING)
