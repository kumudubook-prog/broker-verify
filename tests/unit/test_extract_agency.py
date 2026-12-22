from datetime import date

from bv.core.models import OdooAgency, ParsedDoc
from bv.extract.agency import extract_agency, merge_agency


def _doc(name: str, texts: list[str], markdown: str = "<!-- image -->") -> ParsedDoc:
    return ParsedDoc(
        path=f"/tmp/{name}",
        markdown=markdown,
        spans=[{"text": text, "page": 1} for text in texts],
        pages=[{"page_no": 1, "texts": texts}],
    )


def sample_docs() -> list[ParsedDoc]:
    return [
        _doc(
            "ARF.pdf",
            [
                "AGENCY REGISTRATION FORM", "COMPANY NAME", "TRADE LICENSE NO.",
                "LOTUSBELLA REAL ESTATE L.L.C", "1377059", "EXPIRY DATE", "04/07/2027",
                "RERA NO.", "1377059", "COMPANY AUTHORIZED SIGNATORY", "DESIGNATION",
                "OWNER", "NATIONALITY", "INDIA", "EMAIL ADDRESS", "info@example.com",
                "TELEPHONE NO.", "971 42438653", "BANK ACCOUNT NAME", "BANK ACCOUNT NO.",
                "LOTUSBELLA REAL ESTATE L.L.C", "19308414", "BANK NAME",
                "Abu Dhabi Islamic Bank", "BANK BRANCH", "Sheikh Zayed Road Branch", "IBAN",
                "AE75050000000019308414", "SWIFT CODE", "ABDIAEADXXX",
                "TAX REGISTRATION NO.", "104662203900003", "DUBAI",
            ],
        ),
        _doc(
            "IBAN Certificate.pdf",
            [
                "IBAN Certificate", "To:LOTUSBELLA REAL ESTATE L.L.C",
                "We Abu Dhabi Islamic Bank hereby certify an account with number 19308414 "
                "and the IBAN AE75050000000019308414 (Swift Code: ABDIAEADXXX)",
                "Sheikh Zayed Road Branch",
            ],
        ),
        _doc(
            "passport.pdf",
            [
                "REPUBLIC OF INDIA", "Passport No. 10045822",
                "BINU MURALIDHARAN KUNJUPILLAI", "INDIAN", "T/Date of Expiry", "17/07/2035",
            ],
        ),
    ]


def test_extracts_agency_fields_with_sources():
    result = extract_agency(sample_docs())
    agency = result.agency

    assert agency.full_name == "LOTUSBELLA REAL ESTATE L.L.C"
    assert agency.trade_license_no == "1377059"
    assert agency.vat == "104662203900003"
    assert agency.iban == "AE75050000000019308414"
    assert agency.bank_account_no == "19308414"
    assert agency.bank_name == "Abu Dhabi Islamic Bank"
    assert agency.bank_branch == "Sheikh Zayed Road Branch"
    assert agency.swift == "ABDIAEADXXX"
    assert agency.rera_no == "1377059"
    assert agency.position == "OWNER"
    assert agency.trade_license_expiry == date(2027, 7, 4)

    assert len(result.filled_fields) >= 15
    for field, evidence in result.sources.items():
        assert evidence.doc, field
        assert evidence.page == 1, field
    assert "full_name" in result.as_dict()["fields"]


def test_extraction_uses_ocr_spans_when_markdown_is_empty():
    doc = _doc("Broker Card.pdf", ["Broker Card", "Card Number", "75180", "Expiry Date", "4/7/2027"])
    result = extract_agency([doc])
    assert result.agency.brn_no == "75180"
    assert result.agency.brn_expiry == date(2027, 7, 4)


def test_manual_values_win_by_default():
    extracted = extract_agency(sample_docs()).agency
    manual = OdooAgency(full_name="Manual Agency", vat="MANUAL-VAT")
    merged = merge_agency(manual, extracted)
    assert merged.full_name == "Manual Agency"
    assert merged.vat == "MANUAL-VAT"
    assert merged.iban == extracted.iban

    overwritten = merge_agency(manual, extracted, overwrite=True)
    assert overwritten.full_name == extracted.full_name


def test_empty_docs_produce_empty_record():
    result = extract_agency([])
    assert result.agency == OdooAgency()
    assert result.filled_fields == []
