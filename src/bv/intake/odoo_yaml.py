from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from bv.core.models import OdooAgency
from bv.core.errors import IntakeError


def load_odoo_yaml(path: str | Path) -> OdooAgency:
    """Load an OdooAgency from a YAML file."""
    path = Path(path)
    if not path.exists():
        raise IntakeError(f"Odoo YAML file not found: {path}")

    try:
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    except yaml.YAMLError as e:
        raise IntakeError(f"Invalid YAML syntax: {e}") from e

    if not isinstance(data, dict):
        raise IntakeError(f"YAML root must be a mapping, got {type(data).__name__}")

    try:
        return OdooAgency(**data)
    except ValidationError as e:
        raise IntakeError(f"Invalid Odoo YAML: {e}") from e


def create_odoo_template(path: str | Path) -> None:
    """Create a template Odoo YAML file with all fields commented."""
    template = """# Odoo Agency Record Template
# Fill in the fields below. All fields are optional (omit or set to null).
# Dates must be in DD/MM/YYYY format.

# Company details
full_name: "Example Real Estate LLC"
address: "Office 101, Building A, Business Bay, Dubai"
vat: "100123456700003"

# Trade license
trade_license_no: "123456"
trade_license_expiry: "31/12/2025"

# RERA / Broker card
brn_no: "BRN123456"
brn_expiry: "31/12/2025"
rera_no: "RERA123456"
rera_expiry: "31/12/2025"

# Authorised signatory
authorized_person: "John Doe"
position: "OWNER"

# Bank details
bank_name: "Emirates NBD"
bank_account_name: "Example Real Estate LLC"
bank_account_no: "123456789012345"
iban: "AE070331234567890123456"
bank_branch: "Business Bay Branch"
swift: "EBILAEAD"
"""
    path = Path(path)
    path.write_text(template, encoding="utf-8")