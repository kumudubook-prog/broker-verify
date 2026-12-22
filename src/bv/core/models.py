from __future__ import annotations

from datetime import date, datetime
from typing import Generic, TypeVar

from pydantic import BaseModel, Field as PField, field_validator

T = TypeVar("T")


class Field(BaseModel, Generic[T]):
    value: T | None = None
    confidence: float = 0.0
    page: int | None = None
    bbox: tuple[float, float, float, float] | None = None


class SourceRef(BaseModel):
    doc: str | None = None
    page: int | None = None
    bbox: tuple[float, float, float, float] | None = None


class Finding(BaseModel):
    rule_id: str
    status: str
    expected: str | None = None
    actual: str | None = None
    sources: list[SourceRef] = PField(default_factory=list)
    note: str | None = None


def _parse_ddmmyyyy(v: str | date | None, strict: bool = False) -> date | None:
    if v is None:
        return None
    if isinstance(v, str):
        s = v.strip()
        if not s:
            return None
        for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(s, fmt).date()
            except ValueError:
                continue
        if strict:
            raise ValueError(f"Invalid date format: {v}. Use DD/MM/YYYY")
        return None
    if isinstance(v, date):
        return v
    if strict:
        raise ValueError(f"Invalid date format: {v}. Use DD/MM/YYYY")
    return None


class OdooAgency(BaseModel):
    full_name: str | None = None
    address: str | None = None
    vat: str | None = None
    trade_license_no: str | None = None
    trade_license_expiry: date | None = None
    brn_no: str | None = None
    brn_expiry: date | None = None
    rera_no: str | None = None
    rera_expiry: date | None = None
    authorized_person: str | None = None
    position: str | None = None
    bank_name: str | None = None
    bank_account_name: str | None = None
    bank_account_no: str | None = None
    iban: str | None = None
    bank_branch: str | None = None
    swift: str | None = None
    emirate: str | None = None  # DUBAI, ABU_DHABI, RAS_AL_KHAIMAH, etc.

    @field_validator(
        "trade_license_expiry",
        "brn_expiry",
        "rera_expiry",
        mode="before",
    )
    @classmethod
    def parse_dates(cls, v: str | date | None) -> date | None:
        return _parse_ddmmyyyy(v, strict=True)


class ModelInfo(BaseModel):
    model: str | None = None
    prompt_hash: str | None = None
    doc_hashes: list[str] = PField(default_factory=list)


class CaseResult(BaseModel):
    case_id: str
    findings: list[Finding] = PField(default_factory=list)
    missing_docs: list[str] = PField(default_factory=list)
    model_info: ModelInfo = PField(default_factory=ModelInfo)


class ParsedDoc(BaseModel):
    path: str
    markdown: str = ""
    spans: list[dict] = PField(default_factory=list)
    pages: list[dict] = PField(default_factory=list)
    page_images: list[str] = PField(default_factory=list)
    low_confidence_pages: list[int] = PField(default_factory=list)


class SourceFile(BaseModel):
    path: str
    sha256: str | None = None
    doc_type: str | None = None
    confidence: float = 0.0
