# End-to-End Workflow Documentation

This document describes the complete end-to-end workflow for the Broker Agency Document Verification System, from intake through verification to export.

---

## Overview

The system follows a 4-stage pipeline:

```
┌─────────────┐     ┌─────────────────┐     ┌─────────────┐     ┌─────────────┐
│   INTAKE    │────▶│   DOCUMENTS     │────▶│   VERIFY    │────▶│   EXPORT    │
│  (Odoo)     │     │  (Upload/Parse) │     │  (Engine)   │     │  (Reports)  │
└─────────────┘     └─────────────────┘     └─────────────┘     └─────────────┘
```

---

## Stage 1: Intake — Load Odoo Agency Record

### Methods Available

| Method | Description | Use Case |
|--------|-------------|----------|
| **YAML** | Load from structured YAML file | Single agency, version-controlled records |
| **CSV/Excel** | Load from Odoo export (first row) | Bulk exports, spreadsheet workflows |
| **Manual Entry** | Web form with validation | Ad-hoc entry, testing |

### Data Model (OdooAgency)

All 29 fields matching verification rule IDs:

```yaml
# Company Identity
full_name: "LOTUS BELLA REAL ESTATE LLC"
agent_name: "John Doe"
trade_license_no: "1234567"
vat: "100123456700003"
emirate: "DUBAI"

# Document Expiry (DD/MM/YYYY)
trade_license_expiry: "31/12/2025"
brn_expiry: "31/12/2025"
rera_expiry: "31/12/2025"
signatory_doc_expiry: "31/12/2025"

# Address & Contact
address: "Office 101, Building A, Dubai"
phone: "+971501234567"
email: "contact@lotusbellare.com"

# Authorized Signatory
authorized_person: "John Doe"
position: "OWNER"
nationality: "Indian"

# Bank Details
bank_name: "Emirates NBD"
bank_account_name: "LOTUS BELLA REAL ESTATE LLC"
bank_account_no: "1012345678901"
iban: "AE070260001012345678901"
bank_branch: "Dubai Main Branch"
swift: "EBILAEAD"

# RERA
brn_no: "123456"
rera_no: "RERA-12345"
```

### CLI: Create Template

```bash
# Generate YAML template
bv intake-yaml -o agency.yaml
```

### UI: Intake Tab

1. Select tab: **YAML**, **CSV/Excel**, or **Manual**
2. **YAML/CSV**: Upload file → auto-loads into session
3. **Manual**: Fill all fields → click **Save Manual Entry**
4. Verify loaded record in "Current Odoo Agency Record" section

---

## Stage 2: Documents — Upload & Parse

### Supported Formats

| Format | Parser | Notes |
|--------|--------|-------|
| PDF | Docling v2.154.0 | Multi-page, tables, OCR |
| PNG/JPG | Docling OCR | ID cards, photos |

### Document Types (Auto-Classified)

The system infers document type from filename + content keywords:

| Type | Keywords | Used By Rules |
|------|----------|---------------|
| `trade_license` | trade license, commercial license | full_name, trade_license_no, vat, address, phone, email |
| `passport` | passport | full_name, authorized_person, nationality |
| `emirates_id` | emirates id, eid | full_name, authorized_person, nationality, arf_signature_stroke |
| `tenancy_contract` | tenancy, ejari, lease | address |
| `bank_letter` | bank letter, iban certificate | iban, bank_account_name, bank_name, phone, email |
| `bank_statement` | bank statement | iban, bank_account_name, bank_name |
| `vat_certificate` | vat certificate, tax certificate | vat |
| `rera_card` | rera, broker card, brn | brn_no, rera_no, broker_card_company_name |
| `poa` | power of attorney | signatory_poa (conditional) |
| `utility_bill` | utility bill, dewa | address |
| `agency_registration_form` | arf, agency registration form | arf_fully_filled, arf_signed, arf_company_stamp, arf_signature_stroke |
| `rera_certificate` | rera certificate, office registration | dubai_rera_certificate |
| `abu_dhabi_broker_license` | abu dhabi broker license | abu_dhabi_broker_license |
| `rak_office_registration` | rak office registration | rak_office_registration |
| `moa_mou` | moa, mou, memorandum | moa_mou |

### Caching

- SHA-256 hash of file content
- Cached in `.cache/` directory
- Re-parsing identical files is instant

### CLI: Parse Documents

```bash
# Parse single file
bv parse trade_license.pdf

# Parse multiple (used in verify command)
bv verify -o agency.yaml -d trade_license.pdf -d passport.jpg -d bank_letter.pdf
```

### UI: Documents Tab

1. Drag & drop or browse for PDFs/images
2. Click upload → progress bar shows parsing status
3. Expand each document to view extracted markdown
4. System auto-classifies each document (shown in verification stage)

---

## Stage 3: Verify — Run Checklist Engine

### Verification Engine

Deterministic rule engine using `config/checklist.yaml` with 29 rules.

### Rule Types

| Type | Description | Example |
|------|-------------|---------|
| `fuzzy_match` | Partial ratio ≥ threshold | full_name (92%), address (85%) |
| `exact_match` | Normalized alphanumeric equality | trade_license_no, iban, vat |
| `date_validity` | Not expired (with grace days) | trade_license_expiry, rera_expiry |
| `enum_match` | Value in allowed list | position ∈ [OWNER, MANAGER, PARTNER...] |
| `required_docs` | Document type must exist | required_documents, arf_fully_filled |
| `conditional_required` | Required only if condition met | signatory_poa, emirate-specific rules |

### Conditional Rules

| Rule | Condition | Applies When |
|------|-----------|--------------|
| `signatory_poa` | position ≠ OWNER | Non-owner signatory |
| `dubai_rera_certificate` | emirate = DUBAI | Dubai-based agencies |
| `abu_dhabi_broker_license` | emirate = ABU_DHABI | Abu Dhabi agencies |
| `rak_office_registration` | emirate = RAS_AL_KHAIMAH | RAK agencies |

### Findings Status

| Status | Meaning |
|--------|---------|
| `PASS` | Rule satisfied |
| `FAIL` | Rule not satisfied — requires attention |
| `SKIP` | Field empty in Odoo or condition not met |
| `ERROR` | Rule execution failed |

### Human-in-the-Loop Override

- FAIL/WARNING findings show **Override** checkbox
- Checked overrides are recorded in export
- Does not change status, adds audit trail note

### CLI: Run Verification

```bash
# Full verification with JSON output
bv verify -o agency.yaml \
  -d trade_license.pdf \
  -d passport.jpg \
  -d emirates_id.jpg \
  -d tenancy.pdf \
  -d bank_letter.pdf \
  -d vat_cert.pdf \
  -O results.json
```

### UI: Verify Tab

1. Ensure Intake + Documents complete
2. Click **Run Verification** (primary button)
3. View summary metrics: Passed / Failed / Skipped / Errors
4. Filter findings by status
5. Expand findings for details (expected, actual, sources, note)
6. Check **Override** for reviewed FAIL items
7. Click **Re-run Verification** to refresh

---

## Stage 4: Export — Generate Reports

### Report Formats

| Format | File | Use Case |
|--------|------|----------|
| **JSON** | `verification_*.json` | Machine-readable, API integration, archival |
| **Text** | `summary_*.txt` | Human-readable summary, email, ticket |
| **PDF** | `verification_report_*.pdf` | Compliance audit, sign-off, formal records |

### JSON Export Structure

```json
{
  "agency": { ...OdooAgency fields... },
  "documents": [
    { "path": "...", "markdown": "...", "spans": [...], "sha256": "..." }
  ],
  "findings": [
    {
      "rule_id": "full_name",
      "status": "PASS",
      "expected": "LOTUS BELLA REAL ESTATE LLC",
      "actual": "Best match: 98% (LOTUS BELLA REAL ESTATE LLC)",
      "sources": [{ "doc": "trade_license.pdf", "page": 1 }],
      "note": "Full name matches across documents"
    }
  ],
  "overrides": { "address": true },
  "settings": { ...resolved settings... }
}
```

### PDF Report Structure (Professional Compliance Format)

```
Page 1: Title Page
        - Agency name, report date, confidentiality notice
        - COMPANY & CONTACT DETAILS (7 fields)
        - LICENSING & RERA REGISTRATION (6 fields)

Page 2: AUTHORIZED SIGNATORY (4 fields)
        BANK ACCOUNT INFORMATION (6 fields)
        VERIFICATION SIGN-OFF (4 signature fields)

Page 3: EXECUTIVE SUMMARY
        - Stats boxes: PASSED / FAILED / SKIPPED / TOTAL
        - Failed items detail list
        - Disclaimer
```

**Field Comparison Table Columns:**
| Field | Data in Odoo System | Verified Data | Status |
|-------|---------------------|---------------|--------|
| Full Name | LOTUS BELLA... | LOTUS BELLA... | ✅ MATCH |
| Trade License No | 1234567 | 1234567 | ✅ MATCH |
| Address | Office 101... | Office 101 Building A | ⚠️ MISMATCH |

**Status Values:**
- `MATCH` — Values identical (case-insensitive)
- `MISMATCH` — Values differ
- `MISSING IN ODOO` — Present in docs, not in Odoo
- `MISSING IN DOCS` — Present in Odoo, not found in docs
- `N/A` — Both empty

### CLI: Export (via verify command)

```bash
# JSON output
bv verify -o agency.yaml -d docs/ -O report.json

# Text summary printed to stdout (when -O not used)
bv verify -o agency.yaml -d docs/
```

### UI: Export Tab

1. All three formats available as download buttons
2. **JSON Report** — Complete data for archival/integration
3. **Text Summary** — Human-readable for quick review
4. **PDF Report** — Professional compliance report (requires verification run)
5. Preview expandable section shows full export data

---

## Complete End-to-End Example

### Using Web UI

```bash
# Start the UI
bv ui
# Opens http://127.0.0.1:8501
```

**Step-by-step:**

1. **Intake Tab** → Manual tab → Fill all fields for "LOTUS BELLA REAL ESTATE LLC" → Save Manual Entry
2. **Documents Tab** → Upload 11 files from `/home/orion/Desktop/pro/`:
   - Trade License.pdf
   - Passport.jpg
   - Emirates ID.jpg
   - Tenancy Contract.pdf
   - Bank Letter.pdf
   - VAT Certificate.pdf
   - RERA Card.pdf
   - Agency Registration Form.pdf
   - MOA.pdf
   - POA.pdf (if signatory ≠ OWNER)
   - Dubai RERA Certificate.pdf (if emirate = DUBAI)
3. **Verify Tab** → Click "Run Verification" → Review 30 findings (23 PASS, 3 FAIL, 4 SKIP typical)
4. **Export Tab** → Download all three report formats

### Using CLI

```bash
# 1. Create template (optional)
bv intake-yaml -o lotus_bella.yaml

# 2. Edit lotus_bella.yaml with actual data

# 3. Run verification with all documents
bv verify -o lotus_bella.yaml \
  -d "Desktop/pro/Trade License.pdf" \
  -d "Desktop/pro/Passport.jpg" \
  -d "Desktop/pro/Emirates ID.jpg" \
  -d "Desktop/pro/Tenancy Contract.pdf" \
  -d "Desktop/pro/Bank Letter.pdf" \
  -d "Desktop/pro/VAT Certificate.pdf" \
  -d "Desktop/pro/RERA Card.pdf" \
  -d "Desktop/pro/Agency Registration Form.pdf" \
  -d "Desktop/pro/MOA.pdf" \
  -d "Desktop/pro/Dubai RERA Certificate.pdf" \
  -O lotus_bella_results.json

# 4. Generate PDF report programmatically
python -c "
from bv.core.models import OdooAgency, ParsedDoc, Finding
from bv.export.pdf_report import generate_verification_pdf
import json

with open('lotus_bella_results.json') as f:
    data = json.load(f)

agency = OdooAgency(**data['agency'])
docs = [ParsedDoc(**d) for d in data['documents']]
findings = [Finding(**f) for f in data['findings']]
overrides = data.get('overrides', {})

pdf = generate_verification_pdf(agency, docs, findings, overrides)
with open('lotus_bella_report.pdf', 'wb') as f:
    f.write(pdf)
print('PDF generated: lotus_bella_report.pdf')
"
```

---

## Configuration Reference

### settings.yaml

```yaml
llm:
  base_url: "https://generativelanguage.googleapis.com/v1beta/"
  model: "gemini-1.5-flash"
  temperature: 0
  max_retries: 2
  api_key: "YOUR_API_KEY"

ocr:
  engine: "rapidocr"
  languages: ["en", "arabic"]

matching:
  name_threshold: 92
  address_threshold: 85
```

### checklist.yaml

29 rules with field-name-based IDs. Key sections:
- **Company Identity** (3 rules)
- **Document Expiry** (4 rules)
- **Address** (1 rule)
- **Bank Details** (3 rules)
- **Authorized Signatory** (2 rules)
- **Nationality** (1 rule)
- **Contact** (2 rules)
- **Required Documents** (2 rules including conditional POA)
- **Agent/BRN/RERA Numbers** (3 rules)
- **ARF Review** (4 rules)
- **Emirate-Specific** (3 conditional rules)
- **Broker Card** (1 rule)
- **MOA/MOU** (1 rule)

---

## Troubleshooting

| Issue | Resolution |
|-------|------------|
| "Invalid date format" | Use DD/MM/YYYY exactly (e.g., 31/12/2025) |
| PDF generation fails | Ensure `fpdf2` installed: `uv pip install fpdf2` |
| Unicode errors in PDF | System auto-replaces em-dash, bullets, smart quotes |
| Document not classified | Check filename/content matches keywords in `engine.py:_classify_docs()` |
| Conditional rule not triggering | Verify `emirate` field exactly matches: DUBAI, ABU_DHABI, RAS_AL_KHAIMAH |
| LLM API 404 | Use `https://generativelanguage.googleapis.com/v1beta/` not `/openai/` |
| Streamlit session state error | Date strings stored in session_state, parsed on Save |

---

## Testing

```bash
# Unit tests (all 27 pass)
uv run pytest tests/unit/ -v

# Specific verification tests
uv run pytest tests/unit/test_verify.py -v
```

---

## Architecture Summary

```
src/bv/
├── cli.py                 # Typer CLI (intake-yaml, verify, ui, version)
├── ui.py                  # Streamlit 4-tab UI
├── core/
│   ├── models.py          # Pydantic: OdooAgency, ParsedDoc, Finding, SourceRef
│   ├── config.py          # YAML loaders with caching
│   └── errors.py          # Custom exceptions
├── intake/
│   ├── odoo_yaml.py       # YAML → OdooAgency
│   ├── odoo_csv.py        # CSV/Excel → OdooAgency
│   └── odoo_screens.py    # Screenshot → OdooAgency (LLM vision)
├── parse/
│   ├── docling_parser.py  # PDF → ParsedDoc (Docling + cache)
│   └── ocr.py             # Image → ParsedDoc (Docling OCR)
├── extract/
│   └── llm.py             # OpenAI-compatible client (Gemini, Ollama, vLLM)
├── verify/
│   └── engine.py          # Rule engine (29 rules, 6 types)
└── export/
    └── pdf_report.py      # Professional PDF (FPDF2)
```

---

## Version History

| Version | Changes |
|---------|---------|
| 1.0.0 | Initial release: YAML/CSV intake, Docling parsing, 29-rule engine, JSON/text export |
| 1.1.0 | Added professional PDF export, field-name rule IDs, conditional emirate rules, manual entry date fixes |
| 1.2.0 | Updated README + workflow.md documentation |

---

*Generated for Broker Agency Document Verification System*