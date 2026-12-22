# Broker Agency Document Verification

A local tool that helps broker agencies check their documents and fill in agency records. No cloud service or API key is needed for normal use.

---

## Quick Start

```bash
# Install dependencies
uv sync          # recommended

# Optional: make the `bv` command available directly (so you can run `bv web` without uv run)
uv pip install -e .
```

```bash
# Run the web UI (recommended)
uv run bv web        # opens http://127.0.0.1:8000 in your browser

# Run the Streamlit UI
uv run bv ui         # opens http://127.0.0.1:8501
```

Or, after installing with `uv pip install -e .`, you can simply run:

```bash
bv web
bv ui
```

---

## Folder Location

All commands below should be run from the **`broker-verify`** folder (the one containing this README, with `src/`, `config/`, and `tests/` inside).

---

## What It Does

- Reads uploaded PDF/image documents and extracts key fields (company name, licence numbers, VAT, bank details, emirate, etc.)
- Runs 22 deterministic rules to check for errors or missing information
- Generates reports: JSON, text summary, or PDF with side-by-side comparison tables
- Works offline — no cloud API key needed for the core workflow

---

## Need Help?

- **Run tests**: In the `broker-verify` folder, run `uv run -m pytest tests/unit/ -v`
- **CLI help**: In the `broker-verify` folder, run `bv --help`
- **PDF fonts**: If PDF export has font issues, see `src/bv/export/pdf_report.py` (advanced)