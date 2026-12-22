from __future__ import annotations

import json
import tempfile
from datetime import date
from pathlib import Path

import streamlit as st
from PIL import Image

from bv.core.config import load_settings
from bv.core.models import OdooAgency, ParsedDoc, Finding
from bv.export.csv_report import table_to_csv_bytes, table_to_excel_bytes
from bv.export.pdf_report import generate_verification_pdf
from bv.extract.agency import extract_agency, merge_agency
from bv.intake.odoo_csv import load_odoo_table
from bv.intake.odoo_screens import extract_odoo_screens
from bv.intake.odoo_yaml import load_odoo_yaml
from bv.parse.docling_parser import parse_file
from bv.parse.ocr import parse_image_file
from bv.verify.engine import VerificationEngine


st.set_page_config(
    page_title="Broker Agency Verification",
    page_icon="📋",
    layout="wide",
)


def render_header():
    st.title("📋 Broker Agency Document Verification")
    st.caption("Local, free-to-operate verification for broker agency onboarding")


def render_sidebar():
    with st.sidebar:
        st.header("⚙️ Settings")
        settings = load_settings()

        llm_settings = settings.get("llm", {})

        provider = st.selectbox("LLM Provider", ["OpenAI-Compatible", "Gemini (Direct)"], index=1, key="llm_provider")

        if "last_provider" not in st.session_state:
            st.session_state.last_provider = provider

        if st.session_state.last_provider != provider:
            st.session_state.last_provider = provider
            if provider == "Gemini (Direct)":
                st.session_state.llm_base_url = "https://generativelanguage.googleapis.com/v1beta/"
                st.session_state.llm_model = "gemini-1.5-flash"
            else:
                st.session_state.llm_base_url = "http://localhost:11434/v1"
                st.session_state.llm_model = "qwen2.5vl:7b"
            st.rerun()

        if "llm_base_url" not in st.session_state:
            st.session_state.llm_base_url = "https://generativelanguage.googleapis.com/v1beta/" if provider == "Gemini (Direct)" else "http://localhost:11434/v1"
        if "llm_model" not in st.session_state:
            st.session_state.llm_model = "gemini-1.5-flash" if provider == "Gemini (Direct)" else "qwen2.5vl:7b"

        st.text_input("LLM Base URL", key="llm_base_url")
        st.text_input("LLM Model", key="llm_model")
        st.text_input("LLM API Key", value=llm_settings.get("api_key", ""), key="llm_api_key", type="password", help="Get free key at https://aistudio.google.com/apikey")
        st.number_input("Temperature", value=float(llm_settings.get("temperature", 0.0)), step=0.1, key="llm_temp")
        st.number_input("Max Retries", value=int(llm_settings.get("max_retries", 2)), step=1, key="llm_retries")

        ocr_settings = settings.get("ocr", {})
        st.selectbox("OCR Engine", ["rapidocr", "tesseract"], index=0, key="ocr_engine")
        st.multiselect("OCR Languages", ["en", "arabic", "fr", "de"], default=ocr_settings.get("languages", ["en", "arabic"]), key="ocr_langs")

        matching = settings.get("matching", {})
        st.number_input("Name Threshold", value=int(matching.get("name_threshold", 92)), step=1, key="name_thresh")
        st.number_input("Address Threshold", value=int(matching.get("address_threshold", 85)), step=1, key="addr_thresh")


DATE_FIELDS = ("trade_license_expiry", "brn_expiry", "rera_expiry")
EMIRATE_OPTIONS = ["", "DUBAI", "ABU_DHABI", "RAS_AL_KHAIMAH", "SHARJAH", "AJMAN", "UMM_AL_QUWAIN", "FUJAIRAH"]
MANUAL_TEXT_FIELDS = (
    "full_name",
    "address",
    "vat",
    "trade_license_no",
    "brn_no",
    "rera_no",
    "authorized_person",
    "position",
    "bank_name",
    "bank_account_name",
    "bank_account_no",
    "iban",
    "bank_branch",
    "swift",
)


def _sync_date_strings(agency: OdooAgency) -> None:
    for field_name in DATE_FIELDS:
        value = getattr(agency, field_name)
        st.session_state[f"{field_name}_str"] = value.strftime("%d/%m/%Y") if isinstance(value, date) else ""


def _sync_manual_state(agency: OdooAgency) -> None:
    st.session_state.manual_agency = agency.model_copy(deep=True)
    for field_name in MANUAL_TEXT_FIELDS:
        val = getattr(agency, field_name)
        st.session_state[f"manual_{field_name}"] = str(val) if val is not None else ""
    emirate_val = agency.emirate or ""
    st.session_state.manual_emirate = emirate_val if emirate_val in EMIRATE_OPTIONS else ""
    _sync_date_strings(agency)


def _ensure_manual_state_initialized() -> None:
    if "manual_agency" not in st.session_state:
        st.session_state.manual_agency = OdooAgency()
    agency = st.session_state.manual_agency
    for field_name in MANUAL_TEXT_FIELDS:
        key = f"manual_{field_name}"
        if key not in st.session_state:
            val = getattr(agency, field_name)
            st.session_state[key] = str(val) if val is not None else ""
    if "manual_emirate" not in st.session_state:
        emirate_val = agency.emirate or ""
        st.session_state.manual_emirate = emirate_val if emirate_val in EMIRATE_OPTIONS else ""
    for field_name in DATE_FIELDS:
        key = f"{field_name}_str"
        if key not in st.session_state:
            date_val = getattr(agency, field_name)
            st.session_state[key] = date_val.strftime("%d/%m/%Y") if isinstance(date_val, date) else (str(date_val) if date_val else "")


def _autofill_from_documents(overwrite: bool = False) -> int:
    docs = st.session_state.get("parsed_docs", [])
    if not docs:
        st.warning("Upload supporting documents first")
        return 0
    result = extract_agency(docs)
    st.session_state.extraction = result.as_dict()
    agency = merge_agency(st.session_state.get("odoo_agency"), result.agency, overwrite=overwrite)
    st.session_state.odoo_agency = agency
    _sync_manual_state(agency)
    return len(result.filled_fields)


def _extract_screenshots_to_state(screen_files: list) -> int:
    saved_paths: list[Path] = []
    for uploaded_file in screen_files:
        suffix = Path(uploaded_file.name).suffix or ".png"
        with tempfile.NamedTemporaryFile(mode="wb", suffix=suffix, delete=False) as f:
            f.write(uploaded_file.getvalue())
            saved_paths.append(Path(f.name))
    result = extract_odoo_screens(saved_paths)
    st.session_state.odoo_agency = result.agency
    st.session_state.extraction = {
        **result.extraction.as_dict(),
        "source": "screenshots",
        "texts": result.texts,
    }
    st.session_state.screen_texts = result.texts
    _sync_manual_state(result.agency)
    return len(result.extraction.filled_fields)


def render_odoo_intake():
    st.header("Odoo agency record")

    if st.session_state.get("parsed_docs"):
        if st.button("Auto-fill from uploaded documents", key="autofill_intake", icon=":material/auto_awesome:", width="stretch"):
            count = _autofill_from_documents()
            st.success(f"Filled {count} field(s). Review them below before saving.")
            st.rerun()

    tab_screens, tab1, tab2, tab3 = st.tabs(["Screenshots", "YAML", "CSV/Excel", "Manual"])

    with tab_screens:
        st.subheader("Load from Odoo screenshots")
        st.caption("Upload one or more screenshots of the Odoo Agency Agreement screen to extract text and auto-fill fields.")
        screen_files = st.file_uploader(
            "Upload Odoo screenshots",
            type=["png", "jpg", "jpeg"],
            accept_multiple_files=True,
            key="screen_upload",
        )
        if screen_files:
            sig = tuple((f.name, f.size) for f in screen_files)
            if st.session_state.get("screen_upload_sig") != sig:
                with st.spinner("Extracting text from Odoo screenshots..."):
                    try:
                        count = _extract_screenshots_to_state(screen_files)
                        st.session_state.screen_upload_sig = sig
                        st.session_state.screen_last_count = count
                        st.rerun()
                    except Exception as e:
                        st.error(f"Failed to extract screenshots: {e}")

            if st.session_state.get("screen_upload_sig") == sig:
                count = st.session_state.get("screen_last_count", 0)
                st.success(
                    f"Extracted {count} field(s) from {len(screen_files)} screenshot(s). Review them in the Manual tab."
                )
                if st.button("Re-extract from screenshots", key="reextract_screens", icon=":material/refresh:"):
                    with st.spinner("Re-extracting text from Odoo screenshots..."):
                        try:
                            count = _extract_screenshots_to_state(screen_files)
                            st.session_state.screen_last_count = count
                            st.rerun()
                        except Exception as e:
                            st.error(f"Failed to extract screenshots: {e}")

        screen_texts = st.session_state.get("screen_texts") or []
        if screen_texts:
            with st.expander("Extracted screenshot text", on_change="rerun") as exp:
                if exp.open:
                    for idx, item in enumerate(screen_texts):
                        name = Path(item.get("path", f"screenshot_{idx + 1}.png")).name
                        st.text_area(
                            f"OCR text — {name}",
                            value=item.get("text", ""),
                            height=180,
                            key=f"screen_ocr_text_{idx}",
                        )

    with tab1:
        st.subheader("Load from YAML")
        yaml_file = st.file_uploader("Upload Odoo YAML", type=["yaml", "yml"], key="yaml_upload")
        if yaml_file:
            yaml_sig = (yaml_file.name, yaml_file.size)
            if st.session_state.get("yaml_upload_sig") != yaml_sig:
                with tempfile.NamedTemporaryFile(mode="wb", suffix=".yaml", delete=False) as f:
                    f.write(yaml_file.getvalue())
                    try:
                        agency = load_odoo_yaml(f.name)
                        st.session_state.odoo_agency = agency
                        st.session_state.yaml_upload_sig = yaml_sig
                        _sync_manual_state(agency)
                        st.rerun()
                    except Exception as e:
                        st.error(f"Failed to load: {e}")
            if st.session_state.get("yaml_upload_sig") == yaml_sig:
                st.success("Odoo agency loaded from YAML")

    with tab2:
        st.subheader("Load from CSV/Excel")
        csv_file = st.file_uploader("Upload Odoo Export", type=["csv", "xlsx", "xls"], key="csv_upload")
        if csv_file:
            csv_sig = (csv_file.name, csv_file.size)
            if st.session_state.get("csv_upload_sig") != csv_sig:
                with tempfile.NamedTemporaryFile(mode="wb", suffix=Path(csv_file.name).suffix, delete=False) as f:
                    f.write(csv_file.getvalue())
                    try:
                        agency = load_odoo_table(f.name)
                        st.session_state.odoo_agency = agency
                        st.session_state.csv_upload_sig = csv_sig
                        _sync_manual_state(agency)
                        st.rerun()
                    except Exception as e:
                        st.error(f"Failed to load: {e}")
            if st.session_state.get("csv_upload_sig") == csv_sig:
                st.success("Odoo agency loaded from CSV/Excel")

    with tab3:
        st.subheader("Manual entry")
        _ensure_manual_state_initialized()

        col1, col2 = st.columns(2)
        with col1:
            st.text_input("Full name", key="manual_full_name")
            st.text_area("Address", key="manual_address")
            st.text_input("VAT", key="manual_vat")
        with col2:
            st.text_input("Trade license no", key="manual_trade_license_no")
            st.text_input("Trade license expiry (DD/MM/YYYY)", key="trade_license_expiry_str")
            st.text_input("BRN no", key="manual_brn_no")
            st.text_input("BRN expiry (DD/MM/YYYY)", key="brn_expiry_str")
            st.text_input("RERA no", key="manual_rera_no")
            st.text_input("RERA expiry (DD/MM/YYYY)", key="rera_expiry_str")

        col3, col4 = st.columns(2)
        with col3:
            st.text_input("Authorized person", key="manual_authorized_person")
            st.text_input("Position", key="manual_position")
            st.selectbox("Emirate", EMIRATE_OPTIONS, key="manual_emirate")
        with col4:
            st.text_input("Bank name", key="manual_bank_name")
            st.text_input("Bank account name", key="manual_bank_account_name")
            st.text_input("Bank account no", key="manual_bank_account_no")
            st.text_input("IBAN", key="manual_iban")
            st.text_input("Bank branch", key="manual_bank_branch")
            st.text_input("SWIFT", key="manual_swift")

        if st.button("Save manual entry", key="save_manual", icon=":material/save:"):
            # Parse string dates and update the agency model
            try:
                from bv.core.models import _parse_ddmmyyyy
                payload: dict[str, object] = {}
                for field_name in MANUAL_TEXT_FIELDS:
                    val = str(st.session_state.get(f"manual_{field_name}", "")).strip()
                    payload[field_name] = val or None
                emirate_val = str(st.session_state.get("manual_emirate", "")).strip()
                payload["emirate"] = emirate_val or None
                payload["trade_license_expiry"] = _parse_ddmmyyyy(st.session_state.trade_license_expiry_str)
                payload["brn_expiry"] = _parse_ddmmyyyy(st.session_state.brn_expiry_str)
                payload["rera_expiry"] = _parse_ddmmyyyy(st.session_state.rera_expiry_str)
                saved = OdooAgency(**payload)
                st.session_state.manual_agency = saved
                st.session_state.odoo_agency = saved
                st.success("Manual entry saved")
            except ValueError as e:
                st.error(f"Date parsing error: {e}")

    # Display current agency
    if "odoo_agency" in st.session_state:
        st.divider()
        st.subheader("Current Odoo agency record")
        agency = st.session_state.odoo_agency
        st.json(agency.model_dump())


def render_document_upload():
    st.header("📄 Supporting Documents")
    st.caption("Upload PDFs and images (ID cards, trade licenses, bank statements, etc.)")

    uploaded_files = st.file_uploader(
        "Upload Documents",
        type=["pdf", "png", "jpg", "jpeg"],
        accept_multiple_files=True,
        key="doc_upload"
    )

    if uploaded_files:
        if "parsed_docs" not in st.session_state:
            st.session_state.parsed_docs = []

        progress_bar = st.progress(0)
        status_text = st.empty()

        signatures = st.session_state.setdefault("parsed_signatures", set())
        for idx, uploaded_file in enumerate(uploaded_files):
            # Streamlit reruns this block on every interaction: never parse the
            # same upload twice (that would duplicate it in the final report).
            signature = f"{uploaded_file.name}:{uploaded_file.size}"
            if signature in signatures:
                continue
            status_text.text(f"Parsing {uploaded_file.name}...")
            progress_bar.progress((idx + 1) / len(uploaded_files))

            with tempfile.NamedTemporaryFile(mode="wb", suffix=Path(uploaded_file.name).suffix, delete=False) as f:
                f.write(uploaded_file.read())
                try:
                    if uploaded_file.type == "application/pdf" or uploaded_file.name.lower().endswith(".pdf"):
                        parsed = parse_file(f.name)
                    else:
                        parsed = parse_image_file(f.name)
                    st.session_state.parsed_docs.append(parsed)
                    signatures.add(signature)
                except Exception as e:
                    st.error(f"Failed to parse {uploaded_file.name}: {e}")

        status_text.text("Done!")
        st.success(f"✅ Parsed {len(st.session_state.parsed_docs)} document(s)")

        current = st.session_state.get("odoo_agency")
        if current is None or not any(v not in (None, "") for v in current.model_dump().values()):
            count = _autofill_from_documents()
            if count:
                st.info(f"✨ Auto-filled {count} agency field(s) from the documents. Review them in the Intake tab.")
            else:
                st.warning("No agency fields could be extracted automatically. Enter them in the Intake tab.")

    if "parsed_docs" in st.session_state and st.session_state.parsed_docs:
        if st.button("✨ Re-fill agency record from documents", key="autofill_docs"):
            count = _autofill_from_documents(overwrite=True)
            st.success(f"Filled {count} field(s) - review them in the Intake tab.")
            st.rerun()
        st.divider()
        st.subheader("Parsed Documents")
        for i, doc in enumerate(st.session_state.parsed_docs):
            with st.expander(f"📄 {Path(doc.path).name}"):
                st.text_area("Markdown", doc.markdown, height=200, key=f"md_{i}")
                if doc.spans:
                    st.json(doc.spans)


def render_verification():
    st.header("✅ Verification Results")

    if "odoo_agency" not in st.session_state:
        st.warning("⚠️ Please load an Odoo agency record first")
        return

    if "parsed_docs" not in st.session_state or not st.session_state.parsed_docs:
        st.warning("⚠️ Please upload supporting documents first")
        return

    agency = st.session_state.odoo_agency
    docs = st.session_state.parsed_docs

    # Run verification engine
    if "verification_findings" not in st.session_state:
        if st.button("🔍 Run Verification", type="primary", key="run_verify"):
            with st.spinner("Running verification checks..."):
                engine = VerificationEngine()
                findings = engine.verify(agency, docs)
                st.session_state.verification_findings = findings
                st.rerun()
        st.info("Click 'Run Verification' to execute checklist rules")
        return

    findings = st.session_state.verification_findings

    # Summary metrics
    passed = sum(1 for f in findings if f.status == "PASS")
    failed = sum(1 for f in findings if f.status == "FAIL")
    skipped = sum(1 for f in findings if f.status == "SKIP")
    errors = sum(1 for f in findings if f.status == "ERROR")

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("✅ Passed", passed)
    with col2:
        st.metric("❌ Failed", failed)
    with col3:
        st.metric("⏭️ Skipped", skipped)
    with col4:
        st.metric("💥 Errors", errors)

    if failed > 0:
        st.error(f"⚠️ {failed} verification(s) failed - review required")
    elif errors > 0:
        st.warning(f"⚠️ {errors} rule(s) had errors")
    else:
        st.success("✅ All verifications passed!")

    st.divider()

    # Detailed findings
    st.subheader("Detailed Findings")

    # Filter options
    status_filter = st.selectbox(
        "Filter by status",
        ["All", "PASS", "FAIL", "SKIP", "ERROR"],
        key="status_filter"
    )

    filtered_findings = findings
    if status_filter != "All":
        filtered_findings = [f for f in findings if f.status == status_filter]

    for finding in filtered_findings:
        # Status badge
        status_colors = {
            "PASS": "🟢",
            "FAIL": "🔴",
            "SKIP": "🟡",
            "ERROR": "🟠"
        }
        badge = status_colors.get(finding.status, "⚪")

        with st.expander(f"{badge} **{finding.rule_id}** — {finding.status}", expanded=(finding.status == "FAIL")):
            col1, col2 = st.columns([1, 2])
            with col1:
                st.write(f"**Status:** {finding.status}")
                st.write(f"**Expected:** {finding.expected or 'N/A'}")
            with col2:
                st.write(f"**Actual:** {finding.actual or 'N/A'}")
                if finding.note:
                    st.caption(f"**Note:** {finding.note}")

            if finding.sources:
                st.write("**Sources:**")
                for src in finding.sources:
                    st.caption(f"  📄 {src.doc}" + (f" (p.{src.page})" if src.page else ""))

            # Human-in-the-loop override
            if finding.status in ("FAIL", "WARNING"):
                override_key = f"override_{finding.rule_id}"
                override = st.checkbox(
                    f"✅ Override: Mark as reviewed/accepted",
                    key=override_key,
                )
                if override:
                    st.info("Finding marked as reviewed. This will be noted in export.")

    # Re-run button
    st.divider()
    if st.button("🔄 Re-run Verification", key="rerun_verify"):
        del st.session_state.verification_findings
        st.rerun()


def render_export():
    st.header("📤 Export Results")

    if "odoo_agency" not in st.session_state:
        st.info("No verification results to export")
        return

    agency = st.session_state.odoo_agency
    docs = st.session_state.get("parsed_docs", [])
    findings = st.session_state.get("verification_findings", [])

    # Collect overrides
    overrides = {}
    for finding in findings:
        key = f"override_{finding.rule_id}"
        if st.session_state.get(key, False):
            overrides[finding.rule_id] = True

    # Create human-readable summary
    summary_text = [
        f"Verification Report: {agency.full_name or 'Agency'}",
        f"Date: {date.today().isoformat()}",
        "-" * 30,
        f"Total Findings: {len(findings)}",
        f"Passed: {sum(1 for f in findings if f.status == 'PASS')}",
        f"Failed: {sum(1 for f in findings if f.status == 'FAIL')}",
        "-" * 30,
        "Detailed Findings:"
    ]
    for f in findings:
        summary_text.append(f"[{f.status}] {f.rule_id}: {f.note or 'No notes'}")

    export_data = {
        "agency": agency.model_dump(),
        "documents": [d.model_dump() for d in docs],
        "findings": [f.model_dump() for f in findings],
        "overrides": overrides,
        "settings": load_settings(),
    }

    col1, col2, col3 = st.columns(3)
    with col1:
        st.download_button(
            label="📥 Download JSON Report",
            data=json.dumps(export_data, indent=2, default=str),
            file_name=f"verification_{agency.full_name or 'report'}.json",
            mime="application/json",
        )
    with col2:
        st.download_button(
            label="📥 Download Text Summary",
            data="\n".join(summary_text),
            file_name=f"summary_{agency.full_name or 'report'}.txt",
            mime="text/plain",
        )
    with col3:
        # Generate PDF report
        if findings:
            try:
                pdf_bytes = generate_verification_pdf(agency, docs, findings, overrides, st.session_state.get("extraction"))
                st.download_button(
                    label="📥 Download PDF Report",
                    data=pdf_bytes,
                    file_name=f"verification_report_{agency.full_name or 'report'}.pdf",
                    mime="application/pdf",
                )
            except Exception as e:
                st.error(f"Failed to generate PDF: {e}")
        else:
            st.caption("Run verification first to enable PDF export")

    # CSV and Excel exports
    col_csv, col_xlsx = st.columns(2)
    with col_csv:
        if findings:
            try:
                csv_bytes = table_to_csv_bytes(agency, findings, docs, st.session_state.get("extraction"))
                st.download_button(
                    label="📥 Download CSV Report",
                    data=csv_bytes,
                    file_name=f"verification_report_{agency.full_name or 'report'}.csv",
                    mime="text/csv",
                )
            except Exception as e:
                st.error(f"CSV export failed: {e}")

    with col_xlsx:
        if findings:
            try:
                excel_bytes = table_to_excel_bytes(agency, findings, docs, st.session_state.get("extraction"))
                st.download_button(
                    label="📥 Download Excel Report",
                    data=excel_bytes,
                    file_name=f"verification_report_{agency.full_name or 'report'}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            except Exception as e:
                st.error(f"Excel export failed: {e}")

    # Preview
    with st.expander("📋 Preview Export Data"):
        st.json(export_data)


def main():
    render_header()
    render_sidebar()

    tab1, tab2, tab3, tab4 = st.tabs(["📥 Intake", "📄 Documents", "✅ Verify", "📤 Export"])

    with tab1:
        render_odoo_intake()

    with tab2:
        render_document_upload()

    with tab3:
        render_verification()

    with tab4:
        render_export()


if __name__ == "__main__":
    main()