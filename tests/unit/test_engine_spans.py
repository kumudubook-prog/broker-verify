from datetime import date

from bv.core.models import OdooAgency, ParsedDoc
from bv.core.classify import classify_docs
from bv.verify.engine import VerificationEngine


def scanned_doc() -> ParsedDoc:
    """A scanned page: Docling stores every word in spans, markdown is empty."""
    texts = [
        "Broker Card", "Card Number", "75180", "BINU MURALIDHARAN",
        "Expiry Date", "04/07/2027",
    ]
    return ParsedDoc(
        path="/tmp/Binu Brokercard 2026.pdf",
        markdown="<!-- image -->",
        spans=[{"text": text, "page": 2} for text in texts],
        pages=[{"page_no": 2, "texts": texts}],
    )


def finding_by_id(findings, rule_id):
    return next(f for f in findings if f.rule_id == rule_id)


def test_classification_reads_ocr_spans():
    doc_types = classify_docs([scanned_doc()])
    assert "rera_card" in doc_types


def _emirates_id_doc(emirate: str = "Dubai") -> ParsedDoc:
    texts = [
        "UNITED ARAB EMIRATES FEDERAL AUTHORITY FOR IDENTITY",
        "Resident Identity Card",
        f"Issuing Place: {emirate}",
    ]
    return ParsedDoc(
        path="/tmp/Emirates ID.pdf",
        markdown="<!-- image -->",
        spans=[{"text": text, "page": 1} for text in texts],
        pages=[{"page_no": 1, "texts": texts}],
    )


def test_emirate_verified_against_emirates_id():
    agency = OdooAgency(emirate="DUBAI")
    findings = VerificationEngine().verify(agency, [_emirates_id_doc()])
    by_id = {f.rule_id: f for f in findings}

    assert by_id["V042"].status == "PASS"
    assert by_id["V042"].sources[0].doc.endswith("Emirates ID.pdf")


def test_emirate_fails_against_emirates_id_mismatch():
    agency = OdooAgency(emirate="DUBAI")
    doc = _emirates_id_doc(emirate="Sharjah")
    findings = {f.rule_id: f for f in VerificationEngine().verify(agency, [doc])}
    assert findings["V042"].status == "FAIL"


def test_source_document_missing_fails_rule():
    agency = OdooAgency(emirate="DUBAI")
    doc = ParsedDoc(path="/tmp/passport.pdf", markdown="Place: Dubai")
    findings = {f.rule_id: f for f in VerificationEngine().verify(agency, [doc])}
    assert findings["V042"].status == "FAIL"
    assert "emirates_id" in findings["V042"].note


def test_matching_reads_ocr_spans_and_cites_page():
    agency = OdooAgency(
        full_name="BINU MURALIDHARAN",
        brn_no="75180",
        brn_expiry=date(2027, 7, 4),
    )
    findings = VerificationEngine().verify(agency, [scanned_doc()])

    brn = finding_by_id(findings, "V080")
    assert brn.status == "PASS"
    assert brn.sources and brn.sources[0].page == 2

    name = finding_by_id(findings, "V001")
    assert name.status == "PASS"
    assert name.sources and name.sources[0].page == 2
