# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with this repository.

## Commands

### Setup & Testing
- **Install dependencies**: `uv sync`
- **Run all unit tests**: `uv run -m pytest tests/unit/ -v` (note: `pytest` entry point is not on PATH; use `uv run -m pytest`)
- **Run a single test**: `uv run -m pytest tests/unit/test_extract_agency.py -v`
- **Run integration tests**: `uv run -m pytest tests/integration/ -v`
- **Run all tests**: `uv run -m pytest tests/ -v`

### CLI & UI
- **Run CLI help**: `bv --help` or `bv version`
- **Run FastAPI Web UI**: `bv web` (defaults to http://127.0.0.1:8000)
- **Run Streamlit UI**: `bv ui` (defaults to http://127.0.0.1:8501)
- **Verify documents via CLI**: `bv verify -o agency.yaml -d TL.pdf -O results.json`
- **Export verification data**: `bv export csv` or `bv export excel`

## Architecture & Big Picture

### Data Flow
The tool follows a linear pipeline:
1. **Intake** (`intake/`): Load agency records (Odoo YAML, CSV/Excel, screenshots)
2. **Parse** (`parse/`): Extract text from PDFs/images using Docling OCR (cached by SHA-256)
3. **Extract** (`extract/`): Match document fields to agency model with provenance (FieldEvidence: value, doc, page, snippet)
4. **Verify** (`verify/`): Run deterministic rule engine (`config/checklist.yaml`) against extracted data
5. **Export** (`export/`): Generate JSON, text summary, or PDF/CSV/Excel reports

### Module Layout (`src/bv/`)
- `cli.py`: Typer CLI entry points (`bv`).
- `ui.py`: Streamlit UI entry point.
- `web/`: FastAPI backend and REST API (`server.py`) plus front-end static interface (`static/index.html`).
- `core/`: Pydantic models (`models.py`), YAML config loading (`config.py`), OCR/Markdown text handlers (`text.py`), document classification (`classify.py`), enums, and errors.
- `extract/`: Offline document-to-agency extraction with provenance (`agency.py`) and optional LLM client for screenshots (`llm.py`).
- `intake/`: Odoo YAML, CSV/Excel, and screenshot ingestion.
- `parse/`: Docling PDF parsing & image OCR with SHA-256 caching (`docling_parser.py`).
- `verify/`: Deterministic rule verification engine (`engine.py`) using `config/checklist.yaml`.
- `export/`: PDF report generation with Verified Data & Source Document columns (`pdf_report.py`), CSV/Excel export support (`csv_report.py`).

### Configuration
- **`config/checklist.yaml`**: Defines all 22 verification rules (V001-V081). Each rule specifies type (`field_match`, `flag`, `signature_match`, `date_mismatch`), fields to check, and expected values. Changes here drive verification logic without code changes.

## Key Facts & Patterns

### Field Extraction & Provenance
- All extracted fields use `FieldEvidence` model: `{value, doc, page, snippet}`. This tracks *where* each value came from.
- Document text goes through **deduplication** and **cleaning** to prevent cross-document contamination and normalize variants (email/phone stripping, bank branch validation).
- The extraction pipeline (`extract/agency.py`) routes fields to prevent false positives from screenshot OCR bleeding into formal documents.

### Verification Rules
- 22 deterministic rules in `config/checklist.yaml` (V001-V081) check extracted fields against expected values.
- Rule types: `field_match` (exact/fuzzy matching), `flag` (presence/absence checks), `signature_match` (signatory document validation), `date_mismatch` (date comparison).
- Verification results include source-document references so users can trace failures back to the PDF/image.

### Document Classification
- `TYPE_KEYWORDS` in `classify.py` maps document content to types: `vat_declaration_letter`, `sole_establishment`, `moa_mou`, passports, residency visas, etc.
- Classification drives extraction logic (different rules for different document types).

### Removed Fields
- `agent_name`, `phone`, `email`, `nationality`, `signatory_doc_expiry` have been removed from the `OdooAgency` model and all downstream logic (UI, extraction, verification, export).

## Security Constraints

- Never include sensitive information (API keys, tokens) in code or commits
- Do not commit files likely containing secrets (.env, credentials.json, .claude/settings.local.json)
- Never publish pages impersonating real people or organizations
- Never create forms or flows that collect credentials or payment details under false pretenses