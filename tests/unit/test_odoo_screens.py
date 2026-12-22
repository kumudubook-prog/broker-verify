from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from bv.core.errors import IntakeError
from bv.core.models import ParsedDoc
from bv.extract.agency import AgencyExtraction, FieldEvidence
from bv.extract.llm import LLMClient
from bv.intake.odoo_screens import (
    ScreenIntakeResult,
    extract_agency_from_screen_docs,
    extract_odoo_screens,
    load_odoo_screens,
)


def test_load_odoo_screens_mocked(tmp_path):
    img = tmp_path / "screen1.png"
    img.write_bytes(b"fake image")

    mock_client = MagicMock(spec=LLMClient)
    from bv.intake.odoo_screens import OdooScreenSchema

    mock_client.complete_json.return_value = OdooScreenSchema(
        full_name="Lotus Bella Real Estate LLC",
        trade_license_no="123456",
        iban="AE070331234567890123456",
    )

    agency = load_odoo_screens([img], llm_client=mock_client)
    assert agency.full_name == "Lotus Bella Real Estate LLC"
    assert agency.trade_license_no == "123456"
    assert agency.iban == "AE070331234567890123456"
    assert agency.vat is None


def test_load_odoo_screens_missing_file():
    with pytest.raises(IntakeError, match="not found"):
        load_odoo_screens(["nonexistent.png"])


def test_extract_agency_from_screen_docs_two_column_bboxes():
    # Simulate two-column Odoo form with TOPLEFT coords (t < b), wrapped labels,
    # multiline address, and non-target dates that must not bleed into expiry fields.
    doc1 = ParsedDoc(
        path="screen1.png",
        markdown="",
        spans=[
            # Left column: Full Name, Address (multiline), VAT
            {"text": "Full Name ?", "page": 1, "bbox": [40, 100, 180, 120]},
            {"text": "SIGNATURE REALTY HOMES LLC", "page": 1, "bbox": [240, 100, 520, 120]},
            {"text": "Address ?", "page": 1, "bbox": [40, 140, 180, 160]},
            {"text": "Office 1204, Clover Bay Tower", "page": 1, "bbox": [240, 140, 500, 160]},
            {"text": "Business Bay, Dubai", "page": 1, "bbox": [240, 162, 420, 182]},
            {"text": "VAT ?", "page": 1, "bbox": [40, 200, 120, 220]},
            {"text": "104592837100003", "page": 1, "bbox": [240, 200, 420, 220]},
            # Right column: Trade/Company License No (wrapped), Date of Registration (non-target),
            # Trade/License Expiry Date (wrapped), BRN Number, BRN Expiry Date, Rera Certification...
            {"text": "Trade/Company", "page": 1, "bbox": [600, 100, 760, 118]},
            {"text": "License No ?", "page": 1, "bbox": [600, 118, 750, 136]},
            {"text": "1234567", "page": 1, "bbox": [820, 105, 950, 125]},
            {"text": "Date of Registration", "page": 1, "bbox": [600, 150, 780, 170]},
            {"text": "01/02/2020", "page": 1, "bbox": [820, 150, 950, 170]},
            {"text": "Trade/License", "page": 1, "bbox": [600, 190, 760, 208]},
            {"text": "Expiry Date ?", "page": 1, "bbox": [600, 208, 750, 226]},
            {"text": "15/08/2027", "page": 1, "bbox": [820, 195, 950, 215]},
            {"text": "Trade/RERA", "page": 1, "bbox": [600, 240, 760, 258]},
            {"text": "Certification No ?", "page": 1, "bbox": [600, 258, 780, 276]},
            {"text": "38912", "page": 1, "bbox": [820, 245, 920, 265]},
            {"text": "Rera Certification...", "page": 1, "bbox": [600, 290, 780, 310]},
            {"text": "14/08/2027", "page": 1, "bbox": [820, 290, 950, 310]},
        ],
    )
    # Second screen with BOTTOMLEFT coords (t > b) for bank & signatory details
    doc2 = ParsedDoc(
        path="screen2.png",
        markdown="",
        spans=[
            {"text": "Authorized Person Name ?", "page": 1, "bbox": [40, 500, 220, 480]},
            {"text": "Jane Doe", "page": 1, "bbox": [240, 500, 420, 480]},
            {"text": "Position ?", "page": 1, "bbox": [40, 460, 160, 440]},
            {"text": "Managing Director", "page": 1, "bbox": [240, 460, 420, 440]},
            {"text": "Bank Name ?", "page": 1, "bbox": [600, 500, 760, 480]},
            {"text": "Emirates NBD", "page": 1, "bbox": [820, 500, 980, 480]},
            {"text": "IBAN ?", "page": 1, "bbox": [600, 460, 700, 440]},
            {"text": "AE07 0260 0010 1582 9102 301", "page": 1, "bbox": [820, 460, 1100, 440]},
            {"text": "Swift Code ?", "page": 1, "bbox": [600, 420, 740, 400]},
            {"text": "EBILAEAD", "page": 1, "bbox": [820, 420, 960, 400]},
            {"text": "Bank City ?", "page": 1, "bbox": [600, 380, 740, 360]},
            {"text": "Dubai", "page": 1, "bbox": [820, 380, 920, 360]},
        ],
    )

    extraction = extract_agency_from_screen_docs([doc1, doc2])
    fields = extraction.sources

    assert fields["full_name"].value == "SIGNATURE REALTY HOMES LLC"
    assert fields["address"].value == "Office 1204, Clover Bay Tower, Business Bay, Dubai"
    assert fields["vat"].value == "104592837100003"
    assert fields["trade_license_no"].value == "1234567"
    assert fields["trade_license_expiry"].value == "15/08/2027"
    assert fields["rera_no"].value == "38912"
    assert fields["rera_expiry"].value == "14/08/2027"
    assert fields["authorized_person"].value == "Jane Doe"
    assert fields["position"].value == "Managing Director"
    assert fields["bank_name"].value == "Emirates NBD"
    assert fields["iban"].value == "AE070260001015829102301"
    assert fields["swift"].value == "EBILAEAD"
    assert fields["emirate"].value == "DUBAI"
    assert extraction.agency.emirate == "DUBAI"


def test_extract_agency_from_screen_docs_text_fallback_and_emirate_inference():
    doc = ParsedDoc(
        path="screen_txt.png",
        markdown=(
            "Full Name ? Apex Property Brokers LLC\n"
            "Address ? Al Maryah Island, Abu Dhabi\n"
            "BRN Number ? 55412\n"
            "BRN Expiry Date ? 2028-03-10\n"
            "Owner Authorized Signatory Doc Expiration 01/01/2029\n"
        ),
        spans=[],
    )
    extraction = extract_agency_from_screen_docs([doc])
    assert extraction.sources["full_name"].value == "Apex Property Brokers LLC"
    assert extraction.sources["brn_no"].value == "55412"
    assert extraction.sources["brn_expiry"].value == "10/03/2028"
    assert extraction.sources["emirate"].value == "ABU_DHABI"


def test_extract_odoo_screens_offline_default(tmp_path):
    img = tmp_path / "screen1.png"
    img.write_bytes(b"fake png")
    parsed = ParsedDoc(
        path=str(img),
        markdown="Full Name ? Horizon Homes LLC\nIBAN ? AE070331234567890123456",
        spans=[],
    )
    with patch("bv.intake.odoo_screens.parse_image_file", return_value=parsed) as mock_ocr:
        result = extract_odoo_screens([img])

    mock_ocr.assert_called_once()
    assert isinstance(result, ScreenIntakeResult)
    assert result.agency.full_name == "Horizon Homes LLC"
    assert result.agency.iban == "AE070331234567890123456"
    assert "full_name" in result.extraction.sources
    assert result.texts and result.texts[0]["name"] == "screen1.png"


def test_web_api_agency_screens_endpoint():
    from bv.core.models import OdooAgency
    from bv.web.server import app

    client = TestClient(app)
    bad = client.post(
        "/api/agency/screens",
        files=[("files", ("notes.txt", b"hello", "text/plain"))],
    )
    assert bad.status_code == 415

    fake_agency = OdooAgency(
        full_name="Signature Realty Homes LLC",
        trade_license_no="998877",
        emirate="DUBAI",
    )
    fake_extraction = AgencyExtraction(
        agency=fake_agency,
        sources={
            "full_name": FieldEvidence(
                value="Signature Realty Homes LLC",
                doc="screen1.png",
                page=1,
                snippet="Full Name ? Signature Realty Homes LLC",
            ),
            "trade_license_no": FieldEvidence(
                value="998877",
                doc="screen1.png",
                page=1,
                snippet="Trade/Company License No ? 998877",
            ),
        },
    )
    fake_result = ScreenIntakeResult(
        agency=fake_agency,
        extraction=fake_extraction,
        texts=[{"name": "screen1.png", "text": "Full Name ? Signature Realty Homes LLC"}],
    )

    with patch("bv.web.server.extract_odoo_screens", return_value=fake_result):
        resp = client.post(
            "/api/agency/screens",
            files=[("files", ("screen1.png", b"fake-png-bytes", "image/png"))],
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["values"]["full_name"] == "Signature Realty Homes LLC"
    assert data["values"]["trade_license_no"] == "998877"
    assert data["values"]["emirate"] == "DUBAI"
    assert data["extraction"]["source"] == "screenshots"
    assert data["extraction"]["texts"][0]["name"] == "screen1.png"
