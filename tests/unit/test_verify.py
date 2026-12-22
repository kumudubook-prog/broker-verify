import pytest
from datetime import date, timedelta
from pathlib import Path
from bv.core.models import OdooAgency, ParsedDoc
from bv.verify.engine import VerificationEngine, run_verification


def create_test_agency():
    """Create a test agency with known values."""
    return OdooAgency(
        full_name="Lotus Bella Real Estate LLC",
        address="Office 101, Building A, Business Bay, Dubai",
        vat="100123456700003",
        trade_license_no="123456",
        trade_license_expiry=date.today() + timedelta(days=180),
        brn_no="BRN123456",
        brn_expiry=date.today() + timedelta(days=180),
        rera_no="RERA123456",
        rera_expiry=date.today() + timedelta(days=180),
        authorized_person="John Doe",
        position="OWNER",
        bank_name="Emirates NBD",
        bank_account_name="Lotus Bella Real Estate LLC",
        bank_account_no="123456789012345",
        iban="AE070331234567890123456",
        bank_branch="Business Bay Branch",
        swift="EBILAEAD",
    )


def create_test_docs(tmp_path):
    """Create test parsed documents with matching content."""
    docs = []

    # Trade license document
    doc1 = ParsedDoc(
        path=str(tmp_path / "trade_license.pdf"),
        markdown="""# Trade License

Company: Lotus Bella Real Estate LLC
Trade License No: 123456
VAT: 100123456700003
Address: Office 101, Building A, Business Bay, Dubai
Expiry: 31/12/2025
""",
        spans=[],
        pages=[],
    )
    docs.append(doc1)

    # Bank letter
    doc2 = ParsedDoc(
        path=str(tmp_path / "bank_letter.pdf"),
        markdown="""# Bank Reference Letter

Account Holder: Lotus Bella Real Estate LLC
IBAN: AE070331234567890123456
Bank: Emirates NBD
Branch: Business Bay Branch
SWIFT: EBILAEAD
""",
        spans=[],
        pages=[],
    )
    docs.append(doc2)

    # Passport
    doc3 = ParsedDoc(
        path=str(tmp_path / "passport.pdf"),
        markdown="""# Passport

Name: John Doe
Expiry: 31/12/2030
""",
        spans=[],
        pages=[],
    )
    docs.append(doc3)

    # Emirates ID
    doc4 = ParsedDoc(
        path=str(tmp_path / "emirates_id.pdf"),
        markdown="""# Emirates ID

Name: John Doe
""",
        spans=[],
        pages=[],
    )
    docs.append(doc4)

    # Tenancy contract
    doc5 = ParsedDoc(
        path=str(tmp_path / "tenancy_contract.pdf"),
        markdown="""# Tenancy Contract

Tenant: Lotus Bella Real Estate LLC
Address: Office 101, Building A, Business Bay, Dubai
Ejari: 123456789
""",
        spans=[],
        pages=[],
    )
    docs.append(doc5)

    # VAT certificate
    doc6 = ParsedDoc(
        path=str(tmp_path / "vat_certificate.pdf"),
        markdown="""# VAT Certificate

TRN: 100123456700003
Entity: Lotus Bella Real Estate LLC
""",
        spans=[],
        pages=[],
    )
    docs.append(doc6)

    # RERA card
    doc7 = ParsedDoc(
        path=str(tmp_path / "rera_card.pdf"),
        markdown="""# RERA Broker Card

Broker: John Doe
BRN: BRN123456
RERA: RERA123456
Expiry: 31/12/2025
""",
        spans=[],
        pages=[],
    )
    docs.append(doc7)

    return docs


def test_verification_engine_passes(tmp_path):
    """Test verification with matching documents - all critical rules should pass."""
    agency = create_test_agency()
    docs = create_test_docs(tmp_path)

    engine = VerificationEngine()
    findings = engine.verify(agency, docs)

    # Check critical rules pass
    critical_findings = [f for f in findings if f.status in ("PASS", "FAIL")]

    # Key fields that should match
    name_finding = next((f for f in findings if f.rule_id == "V001"), None)
    assert name_finding is not None
    assert name_finding.status == "PASS"

    license_finding = next((f for f in findings if f.rule_id == "V002"), None)
    assert license_finding is not None
    assert license_finding.status == "PASS"

    iban_finding = next((f for f in findings if f.rule_id == "V030"), None)
    assert iban_finding is not None
    assert iban_finding.status == "PASS"

    # Date validity should pass (future dates)
    expiry_findings = [f for f in findings if f.rule_id in ("V010", "V011", "V012", "V013")]
    for f in expiry_findings:
        assert f.status == "PASS"

    # Required docs should pass
    req_finding = next((f for f in findings if f.rule_id == "V100"), None)
    assert req_finding is not None
    assert req_finding.status == "PASS"


def test_verification_engine_fails_on_mismatch(tmp_path):
    """Test verification fails when documents don't match."""
    agency = create_test_agency()
    # Agency name differs from documents
    agency.full_name = "Different Company Name"

    docs = create_test_docs(tmp_path)

    engine = VerificationEngine()
    findings = engine.verify(agency, docs)

    # Name should fail
    name_finding = next((f for f in findings if f.rule_id == "V001"), None)
    assert name_finding is not None
    assert name_finding.status == "FAIL"


def test_verification_engine_expired_dates(tmp_path):
    """Test date validity fails on expired dates beyond grace period."""
    agency = create_test_agency()
    # Set trade license to expired more than grace period (30 days)
    agency.trade_license_expiry = date.today() - timedelta(days=40)

    docs = create_test_docs(tmp_path)

    engine = VerificationEngine()
    findings = engine.verify(agency, docs)

    expiry_finding = next((f for f in findings if f.rule_id == "V010"), None)
    assert expiry_finding is not None
    assert expiry_finding.status == "FAIL"


def test_verification_engine_conditional_poa(tmp_path):
    """Test conditional POA requirement for non-owner."""
    agency = create_test_agency()
    agency.position = "MANAGER"  # Not OWNER

    docs = create_test_docs(tmp_path)

    engine = VerificationEngine()
    findings = engine.verify(agency, docs)

    poa_finding = next((f for f in findings if f.rule_id == "V101"), None)
    assert poa_finding is not None
    assert poa_finding.status == "FAIL"  # POA missing

    # Now test with OWNER - should skip
    agency.position = "OWNER"
    findings = engine.verify(agency, docs)
    poa_finding = next((f for f in findings if f.rule_id == "V101"), None)
    assert poa_finding is not None
    assert poa_finding.status == "SKIP"


def test_run_verification_convenience(tmp_path):
    """Test the convenience function."""
    agency = create_test_agency()
    docs = create_test_docs(tmp_path)

    findings = run_verification(agency, docs)
    assert len(findings) > 0
    assert all(isinstance(f.rule_id, str) for f in findings)


def test_verification_engine_missing_required_docs(tmp_path):
    """Test missing required documents."""
    agency = create_test_agency()
    # Only provide trade license - missing others
    docs = [create_test_docs(tmp_path)[0]]

    engine = VerificationEngine()
    findings = engine.verify(agency, docs)

    req_finding = next((f for f in findings if f.rule_id == "V100"), None)
    assert req_finding is not None
    assert req_finding.status == "FAIL"
    assert "passport" in req_finding.actual.lower()


def test_verification_skip_empty_field(tmp_path):
    """Test that rules skip when agency field is not set."""
    agency = OdooAgency(full_name="Test Agency")  # Only set full_name
    docs = create_test_docs(tmp_path)

    engine = VerificationEngine()
    findings = engine.verify(agency, docs)

    # Fields not set should be SKIP
    vat_finding = next((f for f in findings if f.rule_id == "V003"), None)
    assert vat_finding is not None
    assert vat_finding.status == "SKIP"