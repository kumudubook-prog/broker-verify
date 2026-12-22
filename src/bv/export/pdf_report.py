from __future__ import annotations

import os
import re
from datetime import date, datetime
from pathlib import Path

from fpdf import FPDF

from bv.core.classify import classify_docs
from bv.core.config import load_checklist
from bv.core.models import OdooAgency, Finding, ParsedDoc
from bv.extract.agency import extract_agency

# Unicode font paths (override on Windows/macOS with DEJAVU_FONT / DEJAVU_BOLD)
DEJAVU_FONT = os.environ.get("DEJAVU_FONT", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
DEJAVU_BOLD = os.environ.get("DEJAVU_BOLD", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")

# Comparison table widths (A4 portrait with 10 mm margins = 200 mm total)
COL_FIELD = 42
COL_ODOO = 48
COL_VERIFIED = 50
COL_SOURCE = 34
COL_STATUS = 26


class PDFReport(FPDF):
    """Professional PDF report generator for broker agency verification."""

    def __init__(self):
        super().__init__(orientation="P", unit="mm", format="A4")
        self.set_auto_page_break(auto=True, margin=20)
        self._page_count = 1
        # Register Unicode fonts
        self.add_font("DejaVu", "", DEJAVU_FONT, uni=True)
        self.add_font("DejaVu", "B", DEJAVU_BOLD, uni=True)

    def header(self):
        if self.page_no() == 1:
            return  # Custom header on first page
        self.set_font("DejaVu", "", 8)
        self.set_text_color(100, 100, 100)
        self.cell(0, 5, "COMPLIANCE & MASTER DATA AUDIT  |  Customer Data Verification Report", align="C")
        self.ln(2)
        self.set_draw_color(0, 51, 102)
        self.set_line_width(0.5)
        self.line(10, self.get_y(), 200, self.get_y())
        self.ln(4)

    def footer(self):
        self.set_y(-15)
        self.set_font("DejaVu", "", 8)
        self.set_text_color(128, 128, 128)
        self.cell(0, 10, f"Page {self.page_no()}/{{nb}}", align="C")

    def add_title_page(self, agency: OdooAgency):
        """Add the title page with agency header."""
        self.add_page()
        # Top margin
        self.ln(15)

        # Title block
        self.set_fill_color(0, 51, 102)
        self.rect(10, 15, 190, 30, "F")

        self.set_font("DejaVu", "B", 22)
        self.set_text_color(255, 255, 255)
        self.set_y(20)
        self.cell(0, 12, "COMPLIANCE & MASTER DATA AUDIT", align="C")
        self.ln(14)
        self.set_font("DejaVu", "", 14)
        self.cell(0, 8, "Customer Data Verification Report", align="C")

        self.ln(20)

        # Subtitle
        self.set_font("DejaVu", "", 10)
        self.set_text_color(80, 80, 80)
        self.cell(0, 6, "Field-by-field comparison of Odoo Agency Agreement records", align="C")
        self.ln(6)
        self.cell(0, 6, "against supporting verification documents.", align="C")

        self.ln(15)

        # Agency info box
        self.set_font("DejaVu", "B", 12)
        self.set_text_color(0, 51, 102)
        self.cell(0, 8, f"Agency: {agency.full_name or 'Unknown'}", align="L")

        self.ln(12)
        self.set_font("DejaVu", "", 10)
        self.set_text_color(60, 60, 60)

        # Report metadata
        today = date.today().strftime("%d/%m/%Y")
        self.cell(90, 6, f"Report Date: {today}")
        self.cell(90, 6, f"Generated: {datetime.now().strftime('%H:%M:%S')}", align="R")
        self.ln(8)
        self.cell(0, 6, "CONFIDENTIAL - For Internal Use Only", align="C")

        self.ln(15)

        # Separator
        self.set_draw_color(0, 51, 102)
        self.set_line_width(0.8)
        self.line(10, self.get_y(), 200, self.get_y())
        self.ln(8)

    def add_section_header(self, title: str):
        """Add a section header with styling."""
        self.ln(4)
        self.set_font("DejaVu", "B", 11)
        self.set_text_color(255, 255, 255)
        self.set_fill_color(0, 51, 102)
        self.cell(0, 8, f"  {title}", fill=True)
        self.ln(10)

    def add_field_row(self, field_name: str, odoo_value: str, verified_value: str, source_value: str = ""):
        """Add a single field comparison row."""
        # Check if values match (case-insensitive, normalized)
        odoo_norm = (odoo_value or "").strip().lower()
        verified_norm = (verified_value or "").strip().lower()

        # Determine status
        if not odoo_norm and not verified_norm:
            status = "N/A"
            status_color = (180, 180, 180)
        elif not odoo_norm:
            status = "MISSING IN ODOO"
            status_color = (200, 150, 0)
        elif not verified_norm:
            status = "MISSING IN DOCS"
            status_color = (200, 150, 0)
        elif odoo_norm == verified_norm:
            status = "MATCH"
            status_color = (0, 150, 0)
        else:
            status = "MISMATCH"
            status_color = (200, 0, 0)

        # Calculate heights needed
        self.set_font("DejaVu", "", 9)
        field_w, odoo_w, verified_w = COL_FIELD, COL_ODOO, COL_VERIFIED
        source_w, status_w = COL_SOURCE, COL_STATUS

        # Estimate lines needed
        def count_lines(text: str, width: int) -> int:
            if not text:
                return 1
            # Rough estimate: characters per line
            chars_per_line = width / 1.8  # approximate for font size 9
            lines = max(1, len(text) / chars_per_line + text.count('\n'))
            return int(lines) + 1

        odoo_lines = count_lines(odoo_value or "", odoo_w)
        verified_lines = count_lines(verified_value or "", verified_w)
        source_lines = count_lines(source_value or "", source_w)
        max_lines = max(odoo_lines, verified_lines, source_lines, 1)
        row_height = max(max_lines * 4.5, 8)

        # Check page break
        if self.get_y() + row_height > 270:
            self.add_page()

        y_start = self.get_y()
        x_start = self.get_x()

        # Sanitize text - keep as-is since DejaVu supports Unicode
        def safe_text(text: str) -> str:
            """Keep text as-is for Unicode font."""
            if not text:
                return "-"
            return text

        # Field name column
        self.set_font("DejaVu", "B", 8)
        self.set_text_color(0, 51, 102)
        self.set_xy(x_start, y_start)
        self.multi_cell(field_w, 4.5, safe_text(field_name), border=1, align="L")

        # Odoo value column
        self.set_font("DejaVu", "", 8)
        self.set_text_color(40, 40, 40)
        self.set_xy(x_start + field_w, y_start)
        self.multi_cell(odoo_w, 4.5, safe_text(odoo_value), border=1, align="L")

        # Verified value column
        self.set_xy(x_start + field_w + odoo_w, y_start)
        self.multi_cell(verified_w, 4.5, safe_text(verified_value), border=1, align="L")

        # Source document column (where the verified value was found)
        self.set_font("DejaVu", "", 7)
        self.set_text_color(90, 90, 90)
        self.set_xy(x_start + field_w + odoo_w + verified_w, y_start)
        self.multi_cell(source_w, 4.5, safe_text(source_value), border=1, align="L")

        # Status column
        self.set_font("DejaVu", "B", 7)
        self.set_text_color(*status_color)
        self.set_xy(x_start + field_w + odoo_w + verified_w + source_w, y_start)
        self.cell(status_w, row_height, status, border=1, align="C")

        # Move to next row
        self.set_y(y_start + row_height)

    def add_table_header(self):
        """Add table column headers."""
        self.set_font("DejaVu", "B", 8)
        self.set_text_color(255, 255, 255)
        self.set_fill_color(0, 51, 102)

        self.cell(COL_FIELD, 7, "Field", border=1, fill=True, align="C")
        self.cell(COL_ODOO, 7, "Data in Odoo System", border=1, fill=True, align="C")
        self.cell(COL_VERIFIED, 7, "Verified Data", border=1, fill=True, align="C")
        self.cell(COL_SOURCE, 7, "Source Document", border=1, fill=True, align="C")
        self.cell(COL_STATUS, 7, "Status", border=1, fill=True, align="C")
        self.ln()

    def add_verification_signoff(self):
        """Add verification sign-off section."""
        self.ln(15)

        # Check page break
        if self.get_y() > 200:
            self.add_page()

        self.set_font("DejaVu", "B", 11)
        self.set_text_color(0, 51, 102)
        self.cell(0, 8, "Verification Sign-Off")
        self.ln(12)

        # Sign-off table
        self.set_font("DejaVu", "", 10)
        self.set_text_color(60, 60, 60)

        fields = [
            ("Verified By (Name)", ""),
            ("Role / Department", ""),
            ("Verification Date", date.today().strftime("%d/%m/%Y")),
            ("Signature", ""),
        ]

        for label, value in fields:
            self.set_font("DejaVu", "B", 9)
            self.cell(55, 10, label, border=1)
            self.set_font("DejaVu", "", 9)
            self.cell(135, 10, value, border=1)
            self.ln()

    def add_summary_page(self, agency: OdooAgency, findings: list[Finding]):
        """Add executive summary page."""
        self.add_page()

        self.set_font("DejaVu", "B", 16)
        self.set_text_color(0, 51, 102)
        self.cell(0, 12, "Executive Summary", align="C")
        self.ln(10)

        # Summary stats
        total = len(findings)
        passed = sum(1 for f in findings if f.status == "PASS")
        failed = sum(1 for f in findings if f.status == "FAIL")
        skipped = sum(1 for f in findings if f.status == "SKIP")
        errors = sum(1 for f in findings if f.status == "ERROR")

        self.set_font("DejaVu", "", 10)
        self.set_text_color(60, 60, 60)

        # Agency info
        self.set_font("DejaVu", "B", 10)
        self.cell(0, 6, f"Agency: {agency.full_name or 'Unknown'}")
        self.ln(8)
        self.set_font("DejaVu", "", 10)
        self.cell(0, 6, f"Trade License: {agency.trade_license_no or 'N/A'}")
        self.ln(6)
        self.cell(0, 6, f"Report Date: {date.today().strftime('%d/%m/%Y')}")
        self.ln(12)

        # Stats boxes
        self.set_font("DejaVu", "B", 10)

        # Passed
        self.set_fill_color(0, 150, 0)
        self.set_text_color(255, 255, 255)
        self.cell(45, 12, f"  PASSED: {passed}", border=1, fill=True, align="C")
        # Failed
        self.set_fill_color(200, 0, 0)
        self.cell(45, 12, f"  FAILED: {failed}", border=1, fill=True, align="C")
        # Skipped
        self.set_fill_color(200, 150, 0)
        self.cell(45, 12, f"  SKIPPED: {skipped}", border=1, fill=True, align="C")
        # Total
        self.set_fill_color(0, 51, 102)
        self.cell(45, 12, f"  TOTAL: {total}", border=1, fill=True, align="C")
        self.ln(15)

        # Sanitize text - keep as-is for Unicode
        def safe_text(text: str) -> str:
            """Keep text as-is for Unicode font."""
            if not text:
                return ""
            return text

        # Failed details if any
        if failed > 0:
            self.set_font("DejaVu", "B", 11)
            self.set_text_color(200, 0, 0)
            self.cell(0, 8, "Failed Verifications Requiring Attention:")
            self.ln(10)

            self.set_font("DejaVu", "", 9)
            self.set_text_color(60, 60, 60)

            for f in findings:
                if f.status == "FAIL":
                    self.set_x(15)
                    self.multi_cell(180, 5, safe_text(f"- {f.rule_id}: {f.note or 'No details'}"))
                    self.ln(2)

        self.ln(10)

        # Disclaimer
        self.set_font("DejaVu", "", 8)
        self.set_text_color(128, 128, 128)
        self.multi_cell(0, 4, "This report is generated automatically based on document verification rules. "
                          "Human review is recommended for all FAIL and SKIP items. "
                          "The verification engine uses fuzzy matching and exact matching algorithms "
                          "with configurable thresholds.")


def _format_verified(value: object) -> str:
    """Render a value found in a document for the 'Verified Data' column."""
    if value is None:
        return ""
    if isinstance(value, date):
        return value.strftime("%d/%m/%Y")
    text = str(value)
    try:  # extraction provenance serialises dates as ISO strings
        return datetime.strptime(text, "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return text


def _source_label(doc: str | None, page: int | None = None) -> str:
    """Short 'filename pN' citation that fits the Source Document column."""
    if not doc:
        return ""
    path = Path(doc)
    name = re.sub(r"\s+", " ", path.name).strip()
    if len(name) > 26:
        keep = max(8, 26 - len(path.suffix))
        name = path.stem[:keep].rstrip(" _-") + "…" + path.suffix
    return f"{name} p{page}" if page else name


def build_verified_maps(
    docs: list[ParsedDoc] | None = None,
    findings: list[Finding] | None = None,
    extraction: dict | None = None,
) -> tuple[dict[str, str], dict[str, str]]:
    """Return ``(values, source_documents)`` keyed by agency field name.

    Extraction provenance is preferred because it contains clean field values;
    findings are only a fallback (their ``actual`` text is a match diagnostic).
    """
    verified: dict[str, str] = {}
    sources: dict[str, str] = {}

    # Always derive values from the documents when they are available: the
    # case's `extraction` state may be empty (e.g. the Odoo record was entered
    # manually) and must not suppress the document data.
    if docs:
        result = extract_agency(docs)
        for field, evidence in result.sources.items():
            verified[field] = _format_verified(evidence.value)
            sources[field] = _source_label(evidence.doc, evidence.page)

    # The emirate is specifically checked against the Emirates ID, so show
    # the value read from that document rather than another file.
    if docs:
        eid_paths = set(classify_docs(docs).get("emirates_id", []))
        eid_docs = [doc for doc in docs if doc.path in eid_paths]
        if eid_docs:
            eid_result = extract_agency(eid_docs)
            evidence = eid_result.sources.get("emirate")
            if evidence and evidence.value:
                verified["emirate"] = _format_verified(evidence.value)
                sources["emirate"] = _source_label(evidence.doc, evidence.page)

    # Provenance from the UI, when present, refines/confirms the same values.
    if isinstance(extraction, dict):
        for field, evidence in (extraction.get("fields") or {}).items():
            value = evidence.get("value") if isinstance(evidence, dict) else evidence
            if value not in (None, ""):
                verified[field] = _format_verified(value)
                if isinstance(evidence, dict):
                    sources[field] = _source_label(evidence.get("doc"), evidence.get("page"))

    # Fall back to rule findings for fields the extractor could not fill.
    rules = {rule.get("id"): rule.get("field") for rule in load_checklist().get("rules", [])}
    for finding in findings or []:
        field = rules.get(finding.rule_id)
        if not field or field in verified:
            continue
        if finding.status in ("PASS", "FAIL") and finding.actual:
            verified[field] = finding.actual
            if finding.sources:
                source = finding.sources[0]
                sources[field] = _source_label(source.doc, source.page)
        elif finding.status == "SKIP":
            verified[field] = "Not verified (field empty in Odoo)"
    return verified, sources


def build_verified_map(
    docs: list[ParsedDoc] | None = None,
    findings: list[Finding] | None = None,
    extraction: dict | None = None,
) -> dict[str, str]:
    """Backward-compatible wrapper returning only the verified values."""
    return build_verified_maps(docs, findings, extraction)[0]


def generate_verification_pdf(
    agency: OdooAgency,
    docs: list[ParsedDoc],
    findings: list[Finding],
    overrides: dict[str, bool] | None = None,
    extraction: dict | None = None,
) -> bytes:
    """
    Generate a professional PDF verification report.

    Args:
        agency: The Odoo agency record
        docs: List of parsed supporting documents
        findings: List of verification findings
        overrides: Dict of rule_id -> True for human-overridden findings

    Returns:
        PDF as bytes
    """
    overrides = overrides or {}
    pdf = PDFReport()
    pdf.alias_nb_pages()

    # Key by *field name* - the report table looks values up by field name.
    verified_map, source_map = build_verified_maps(docs, findings, extraction)

    # Helper to get agency field value as string
    def get_agency_value(field: str) -> str:
        val = getattr(agency, field, None)
        if val is None:
            return ""
        if isinstance(val, date):
            return val.strftime("%d/%m/%Y")
        return str(val)

    # ===== PAGE 1: Title + Company & Contact + Licensing =====
    pdf.add_title_page(agency)

    # Company & Contact Details
    pdf.add_section_header("COMPANY & CONTACT DETAILS")
    pdf.add_table_header()

    contact_fields = [
        ("Full Name", "full_name"),
        ("Address", "address"),
        ("Emirate", "emirate"),
        ("VAT", "vat"),
    ]

    for label, field in contact_fields:
        odoo_val = get_agency_value(field)
        verified_val = verified_map.get(field, "")
        pdf.add_field_row(label, odoo_val, verified_val, source_map.get(field, ""))

    # Licensing & RERA Registration
    pdf.add_section_header("LICENSING & RERA REGISTRATION")
    pdf.add_table_header()

    license_fields = [
        ("Trade License No", "trade_license_no"),
        ("Trade License Expiry (DD/MM/YYYY)", "trade_license_expiry"),
        ("BRN No", "brn_no"),
        ("BRN Expiry (DD/MM/YYYY)", "brn_expiry"),
        ("RERA No", "rera_no"),
        ("RERA Expiry (DD/MM/YYYY)", "rera_expiry"),
    ]

    for label, field in license_fields:
        odoo_val = get_agency_value(field)
        verified_val = verified_map.get(field, "")
        pdf.add_field_row(label, odoo_val, verified_val, source_map.get(field, ""))

    # ===== PAGE 2: Authorized Signatory + Bank =====
    # Authorized Signatory
    pdf.add_section_header("AUTHORIZED SIGNATORY")
    pdf.add_table_header()

    signatory_fields = [
        ("Authorized Person", "authorized_person"),
        ("Position", "position"),
    ]

    for label, field in signatory_fields:
        odoo_val = get_agency_value(field)
        verified_val = verified_map.get(field, "")
        pdf.add_field_row(label, odoo_val, verified_val, source_map.get(field, ""))

    # Bank Account Information
    pdf.add_section_header("BANK ACCOUNT INFORMATION")
    pdf.add_table_header()

    bank_fields = [
        ("Bank Name", "bank_name"),
        ("Bank Account Name", "bank_account_name"),
        ("Bank Account No", "bank_account_no"),
        ("IBAN", "iban"),
        ("Bank Branch", "bank_branch"),
        ("SWIFT", "swift"),
    ]

    for label, field in bank_fields:
        odoo_val = get_agency_value(field)
        verified_val = verified_map.get(field, "")
        pdf.add_field_row(label, odoo_val, verified_val, source_map.get(field, ""))

    # Verification Sign-Off
    pdf.add_verification_signoff()

    # ===== PAGE 3: Executive Summary =====
    pdf.add_summary_page(agency, findings)

    # Output
    return bytes(pdf.output())