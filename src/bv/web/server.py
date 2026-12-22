"""FastAPI backend for the broker-verify web UI.

Each browser session gets its own case (tracked by a cookie), so several
employees can use the same server without overwriting each other's work.
Cases are held in memory and expire after 24 hours of inactivity.

Run with:  bv web   (or: uvicorn bv.web.server:app)
"""
from __future__ import annotations

import base64
import hmac
import json
import os
import re
import tempfile
import time
import uuid
from datetime import date
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ValidationError

from bv.core.config import load_settings
from bv.core.models import OdooAgency, ParsedDoc
from bv.core.text import doc_text
from bv.export.pdf_report import generate_verification_pdf
from bv.export.csv_report import table_to_csv_bytes, table_to_excel_bytes
from bv.extract.agency import extract_agency, merge_agency
from bv.intake.odoo_csv import load_odoo_table
from bv.intake.odoo_screens import extract_odoo_screens
from bv.intake.odoo_yaml import load_odoo_yaml
from bv.parse.docling_parser import parse_file
from bv.parse.ocr import parse_image_file
from bv.verify.engine import VerificationEngine

app = FastAPI(title="broker-verify")
# Persist uploads when deployed in Docker; fall back to a temp dir locally.
UPLOAD_DIR = Path(os.environ.get("BV_UPLOAD_DIR") or tempfile.mkdtemp(prefix="bv_uploads_"))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
ALLOWED = {".pdf", ".png", ".jpg", ".jpeg"}
SCREEN_ALLOWED = {".png", ".jpg", ".jpeg"}

COOKIE = "bv_case"
CASE_TTL = 24 * 60 * 60  # seconds
MAX_CASES = 200


class Case:
    """One browser session's work (held in memory only)."""

    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self.extra: list[dict[str, str]] = []
        self.agency: OdooAgency | None = None
        self.docs: list[ParsedDoc] = []
        self.findings: list = []
        self.overrides: dict[str, bool] = {}
        self.extraction: dict = {}
        self.created = time.time()


CASES: dict[str, Case] = {}
_classify = VerificationEngine._classify_docs  # does not use self

# Optional shared-password protection for internet access. Set both variables
# to enable HTTP Basic auth (use it only over HTTPS / a Cloudflare tunnel).
BASIC_USER = os.environ.get("BV_USERNAME")
BASIC_PASS = os.environ.get("BV_PASSWORD")


@app.middleware("http")
async def auth_middleware(request: Request, call_next):
    if not BASIC_USER or not BASIC_PASS:
        return await call_next(request)
    header = request.headers.get("authorization", "")
    if header.lower().startswith("basic "):
        try:
            user, password = base64.b64decode(header.split(None, 1)[1]).decode().split(":", 1)
            if hmac.compare_digest(user, BASIC_USER) and hmac.compare_digest(password, BASIC_PASS):
                return await call_next(request)
        except (ValueError, UnicodeDecodeError):
            pass
    return Response(
        "Authentication required",
        status_code=401,
        headers={"WWW-Authenticate": 'Basic realm="Broker Verification", charset="UTF-8"'},
    )


def _prune_cases() -> None:
    now = time.time()
    for key in [k for k, case in CASES.items() if now - case.created > CASE_TTL]:
        CASES.pop(key, None)
    while len(CASES) > MAX_CASES:
        CASES.pop(next(iter(CASES)))


@app.middleware("http")
async def case_middleware(request: Request, call_next):
    """Attach a per-browser case to every API request."""
    if not request.url.path.startswith("/api/"):
        return await call_next(request)
    case_id = request.cookies.get(COOKIE)
    new_cookie = not case_id or case_id not in CASES
    if new_cookie:
        _prune_cases()
        case_id = uuid.uuid4().hex
        CASES[case_id] = Case()
    request.state.case_id = case_id
    response = await call_next(request)
    if new_cookie:
        response.set_cookie(COOKIE, case_id, httponly=True, samesite="lax", max_age=CASE_TTL)
    return response


def _case(request: Request) -> Case:
    return CASES[request.state.case_id]


def _values_from(agency: OdooAgency) -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in agency.model_dump().items():
        out[k] = v.strftime("%d/%m/%Y") if isinstance(v, date) else ("" if v is None else str(v))
    return out


def _set_agency(case: Case, agency: OdooAgency, extra: list[dict[str, str]] | None = None, extraction: dict | None = None) -> None:
    case.agency = agency
    case.values = _values_from(agency)
    case.extra = extra or []
    case.findings = []
    case.overrides = {}
    case.extraction = extraction or {}


def _apply_extraction(case: Case, *, overwrite: bool = False) -> int:
    """Fill the current record from the uploaded documents; return field count."""
    if not case.docs:
        raise HTTPException(400, "Upload at least one document first.")
    result = extract_agency(case.docs)
    agency = merge_agency(case.agency, result.agency, overwrite=overwrite)
    _set_agency(case, agency, case.extra, result.as_dict())
    return len(result.filled_fields)


def _config_status() -> dict:
    try:
        VerificationEngine()
        return {"ok": True}
    except Exception as e:  # missing checklist.yaml, bad YAML, ...
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def _doc_view(d: ParsedDoc) -> dict:
    p = Path(d.path)
    return {
        "name": p.name,
        "ext": p.suffix.lstrip(".").upper()[:4],
        "pages": len(d.pages) or 1,
        "chars": len(doc_text(d)),
        "types": sorted(_classify(None, [d]).keys()),
        "markdown": d.markdown,
    }


def _state(case: Case) -> dict:
    return {
        "values": case.values,
        "extra": case.extra,
        "agency_saved": case.agency is not None,
        "docs": [_doc_view(d) for d in case.docs],
        "findings": [f.model_dump() for f in case.findings],
        "overrides": case.overrides,
        "extraction": case.extraction,
        "config": _config_status(),
    }


@app.post("/api/case/reset")
def reset_case(request: Request) -> dict:
    """Start a fresh case without changing the session cookie."""
    CASES[request.state.case_id] = Case()
    return _state(_case(request))


@app.get("/api/state")
def get_state(request: Request) -> dict:
    return _state(_case(request))


class AgencyIn(BaseModel):
    values: dict[str, str] = {}
    extra: list[dict[str, str]] = []


@app.post("/api/agency")
def save_agency(body: AgencyIn, request: Request) -> dict:
    case = _case(request)
    clean = {k: (body.values.get(k, "").strip() or None) for k in OdooAgency.model_fields}
    try:
        agency = OdooAgency(**clean)
    except ValidationError as e:
        msgs = [f"{'.'.join(map(str, err['loc']))}: {err['msg'].replace('Value error, ', '')}" for err in e.errors()]
        raise HTTPException(422, "; ".join(msgs))
    extra = [{"k": x.get("k", "").strip(), "v": x.get("v", "")} for x in body.extra if x.get("k", "").strip()]
    _set_agency(case, agency, extra)
    return _state(case)


def _save_upload(up: UploadFile, name: str) -> Path:
    dest = UPLOAD_DIR / name
    n = 1
    while dest.exists():
        dest = UPLOAD_DIR / f"{Path(name).stem}_{n}{Path(name).suffix}"
        n += 1
    dest.write_bytes(up.file.read())
    return dest


class ExtractIn(BaseModel):
    overwrite: bool = False


@app.post("/api/agency/extract")
def agency_from_documents(request: Request, body: ExtractIn | None = None) -> dict:
    """Derive as many Odoo fields as possible from the uploaded documents."""
    case = _case(request)
    try:
        _apply_extraction(case, overwrite=bool(body and body.overwrite))
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(422, f"Could not extract agency details: {e}")
    return _state(case)


@app.post("/api/agency/yaml")
def agency_from_yaml(request: Request, file: UploadFile = File(...)) -> dict:
    case = _case(request)
    path = _save_upload(file, "intake.yaml")
    try:
        _set_agency(case, load_odoo_yaml(path))
    except Exception as e:
        raise HTTPException(422, str(e))
    return _state(case)


@app.post("/api/agency/table")
def agency_from_table(request: Request, file: UploadFile = File(...)) -> dict:
    case = _case(request)
    suffix = Path(file.filename or "").suffix.lower() or ".csv"
    path = _save_upload(file, f"intake{suffix}")
    try:
        _set_agency(case, load_odoo_table(path))
    except Exception as e:
        raise HTTPException(422, str(e))
    return _state(case)


@app.post("/api/agency/screens")
def agency_from_screens(request: Request, files: list[UploadFile] = File(...)) -> dict:
    """Extract agency fields via OCR from uploaded Odoo UI screenshots."""
    case = _case(request)
    if not files:
        raise HTTPException(400, "Upload at least one screenshot image.")
    paths: list[Path] = []
    for up in files:
        name = Path(up.filename or "screenshot.png").name
        suffix = Path(name).suffix.lower()
        if suffix not in SCREEN_ALLOWED:
            raise HTTPException(415, f"{name}: only PNG and JPG screenshots are supported")
        paths.append(_save_upload(up, f"screen_{name}"))
    try:
        result = extract_odoo_screens(paths)
        extraction_payload = {
            **result.extraction.as_dict(),
            "source": "screenshots",
            "texts": result.texts,
        }
        _set_agency(case, result.agency, case.extra, extraction_payload)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(422, f"Could not extract agency details from screenshots: {e}")
    return _state(case)


@app.post("/api/documents")
def add_documents(request: Request, files: list[UploadFile] = File(...)) -> dict:
    case = _case(request)
    for up in files:
        name = Path(up.filename or "upload").name
        suffix = Path(name).suffix.lower()
        if suffix not in ALLOWED:
            raise HTTPException(415, f"{name}: only PDF, PNG and JPG files are supported")
        dest = _save_upload(up, name)
        try:
            parsed = parse_file(dest) if suffix == ".pdf" else parse_image_file(dest)
        except Exception as e:
            dest.unlink(missing_ok=True)
            raise HTTPException(422, f"{name}: {e}")
        case.docs.append(parsed)
    case.findings, case.overrides = [], {}
    # A fresh case has no Odoo record: fill it from the documents so the
    # checklist has something to compare against instead of skipping everything.
    if case.agency is None or all(not value for value in case.values.values()):
        try:
            _apply_extraction(case)
        except Exception:
            pass  # uploading must still succeed if extraction finds nothing
    return _state(case)


@app.delete("/api/documents/{idx}")
def delete_document(idx: int, request: Request) -> dict:
    case = _case(request)
    if not 0 <= idx < len(case.docs):
        raise HTTPException(404, "Document not found")
    case.docs.pop(idx)
    case.findings, case.overrides = [], {}
    return _state(case)


@app.post("/api/verify")
def verify(request: Request) -> dict:
    case = _case(request)
    if case.agency is None:
        raise HTTPException(400, "Save the agency record first.")
    if not case.docs:
        raise HTTPException(400, "Upload at least one document first.")
    try:
        case.findings = VerificationEngine().verify(case.agency, case.docs)
    except Exception as e:
        raise HTTPException(500, f"{type(e).__name__}: {e}")
    case.overrides = {}
    return _state(case)


@app.put("/api/overrides")
def set_overrides(body: dict[str, bool], request: Request) -> dict:
    _case(request).overrides = {k: True for k, v in body.items() if v}
    return {"ok": True}


# ---------- export ----------

def _safe(name: str | None) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name or "report").strip("_") or "report"


def _settings_redacted() -> dict:
    try:
        s = json.loads(json.dumps(load_settings(), default=str))
    except Exception:
        return {}
    llm = s.get("llm")
    if isinstance(llm, dict) and llm.get("api_key"):
        llm["api_key"] = "***"  # never write the API key into a report
    return s


def _summary_text(case: Case) -> str:
    a, f = case.agency, case.findings
    count = lambda s: sum(1 for x in f if x.status == s)
    lines = [
        f"Verification Report: {a.full_name or 'Agency'}",
        f"Date: {date.today().isoformat()}",
        "-" * 30,
        f"Total Findings: {len(f)}",
        f"Passed: {count('PASS')}",
        f"Failed: {count('FAIL')}",
        f"Skipped: {count('SKIP')}",
        f"Errors: {count('ERROR')}",
        "-" * 30,
        "Detailed Findings:",
    ]
    for x in f:
        tag = " [OVERRIDDEN]" if case.overrides.get(x.rule_id) else ""
        lines.append(f"[{x.status}] {x.rule_id}: {x.note or 'No notes'}{tag}")
    return "\n".join(lines)


@app.get("/api/export/{kind}")
def export(kind: str, request: Request, inline: int = 0) -> Response:
    case = _case(request)
    if case.agency is None or not case.findings:
        raise HTTPException(400, "Run verification first.")
    base = _safe(case.agency.full_name)
    disp = "inline" if inline else "attachment"
    if kind == "json":
        agency = case.agency.model_dump()
        agency["additional"] = {x["k"]: x["v"] for x in case.extra}
        data = {
            "agency": agency,
            "documents": [d.model_dump() for d in case.docs],
            "findings": [f.model_dump() for f in case.findings],
            "overrides": case.overrides,
            "settings": _settings_redacted(),
        }
        body, mime, fname = json.dumps(data, indent=2, default=str), "application/json", f"verification_{base}.json"
    elif kind == "text":
        body, mime, fname = _summary_text(case), "text/plain; charset=utf-8", f"summary_{base}.txt"
    elif kind == "pdf":
        try:
            body = generate_verification_pdf(case.agency, case.docs, case.findings, case.overrides, case.extraction)
        except Exception as e:
            raise HTTPException(500, f"Failed to generate PDF: {e}")
        mime, fname = "application/pdf", f"verification_report_{base}.pdf"
    elif kind == "csv":
        body = table_to_csv_bytes(case.agency, case.findings, case.docs, case.extraction)
        mime, fname = "text/csv; charset=utf-8", f"verification_report_{base}.csv"
    elif kind == "xlsx":
        body = table_to_excel_bytes(case.agency, case.findings, case.docs, case.extraction)
        mime, fname = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", f"verification_report_{base}.xlsx"
    else:
        raise HTTPException(404, "Unknown export type")
    return Response(body, media_type=mime, headers={"Content-Disposition": f'{disp}; filename="{fname}"'})


app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="static")
