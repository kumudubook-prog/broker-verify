from datetime import date

from bv.core.models import Finding, OdooAgency, ParsedDoc
from bv.export.pdf_report import build_verified_map, build_verified_maps, generate_verification_pdf
from bv.extract.agency import extract_agency


def _doc(name: str, texts: list[str]) -> ParsedDoc:
    return ParsedDoc(
        path=f"/tmp/{name}",
        markdown="<!-- image -->",
        spans=[{"text": t, "page": 1} for t in texts],
        pages=[{"page_no": 1, "texts": texts}],
    )


def docs() -> list[ParsedDoc]:
    return [
        _doc(
            "ARF.pdf",
            [
                "AGENCY REGISTRATION FORM", "COMPANY NAME", "TRADE LICENSE NO.",
                "LOTUSBELLA REAL ESTATE L.L.C", "1377059", "EXPIRY DATE", "04/07/2027",
                "VAT", "104662203900003",
            ],
        ),
        _doc("IBAN Certificate.pdf", ["IBAN Certificate", "IBAN AE75050000000019308414"]),
    ]


def test_verified_map_uses_extraction_provenance():
    extraction = extract_agency(docs()).as_dict()
    verified = build_verified_map(docs(), [], extraction)

    assert verified["full_name"] == "LOTUSBELLA REAL ESTATE L.L.C"
    assert verified["trade_license_no"] == "1377059"
    assert verified["trade_license_expiry"] == "04/07/2027"
    assert verified["vat"] == "104662203900003"
    assert verified["iban"] == "AE75050000000019308414"


def test_verified_map_from_documents_without_extraction():
    verified = build_verified_map(docs(), [])
    assert verified["full_name"] == "LOTUSBELLA REAL ESTATE L.L.C"
    assert verified["trade_license_expiry"] == "04/07/2027"


def test_verified_map_uses_emirates_id_for_emirate():
    case_docs = docs() + [
        _doc(
            "Emirates ID.pdf",
            [
                "Resident Identity Card", "Nationality: India", "Issuing Place: Dubai",
            ],
        )
    ]
    verified = build_verified_map(case_docs, [], {})
    assert verified["emirate"] == "DUBAI"


def test_verified_map_ignores_empty_extraction_state():
    # Manually saving an Odoo record clears the case's extraction state.
    verified = build_verified_map(docs(), [], {})
    assert verified["full_name"] == "LOTUSBELLA REAL ESTATE L.L.C"
    assert verified["trade_license_no"] == "1377059"


def test_source_map_names_the_document_and_page():
    values, sources = build_verified_maps(docs(), [])
    assert values["full_name"] == "LOTUSBELLA REAL ESTATE L.L.C"
    assert sources["full_name"] == "ARF.pdf p1"
    assert sources["iban"] == "IBAN Certificate.pdf p1"


def test_source_map_uses_emirates_id_for_emirate():
    case_docs = docs() + [
        _doc("Emirates ID.pdf", ["Resident Identity Card", "Nationality: India", "Issuing Place: Dubai"])
    ]
    _values, sources = build_verified_maps(case_docs, [], {})
    assert sources["emirate"] == "Emirates ID.pdf p1"


def test_verified_map_falls_back_to_findings():
    findings = [Finding(rule_id="V001", status="PASS", actual="Best match: 100% (LOTUSBELLA REAL ESTATE L.L.C)")]
    verified = build_verified_map([], findings)
    assert verified["full_name"] == findings[0].actual


def test_pdf_report_contains_verified_column_data():
    agency = OdooAgency(
        full_name="LOTUSBELLA REAL ESTATE L.L.C",
        trade_license_no="1377059",
        trade_license_expiry=date(2027, 7, 4),
    )
    findings = [
        Finding(rule_id="V001", status="PASS", actual="Best match: 100% (...)"),
        Finding(rule_id="V002", status="PASS", actual="Found: 1377059"),
    ]
    pdf_bytes = generate_verification_pdf(agency, docs(), findings, {}, extract_agency(docs()).as_dict())
    assert pdf_bytes.startswith(b"%PDF")
    assert len(pdf_bytes) > 2000
