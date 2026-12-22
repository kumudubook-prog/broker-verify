"""Derive an Odoo agency record from uploaded, already-parsed documents.

The verification engine compares an Odoo record with the supporting files.  When
an operator just uploads the files, that record must be filled in first.  This
module does so *offline and deterministically* from the text Docling extracted
(markdown plus OCR spans), so it works without an LLM endpoint.

Every value carries provenance (document + page) so a reviewer can check it.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable, Iterable

from bv.core.classify import classify_doc
from bv.core.config import load_checklist
from bv.core.models import OdooAgency, ParsedDoc
from bv.core.text import doc_pages, doc_text, flat_text
from bv.extract.screenshot_patterns import extract_field_from_screenshot
from bv.extract.ultra_aggressive_patterns import extract_field_ultra_aggressive

_I = re.IGNORECASE

# ---------------------------------------------------------------------------
# result types
# ---------------------------------------------------------------------------


@dataclass
class FieldEvidence:
    value: Any
    doc: str
    page: int | None = None
    snippet: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "value": self.value.isoformat() if isinstance(self.value, date) else self.value,
            "doc": self.doc,
            "page": self.page,
            "snippet": self.snippet[:200],
        }


@dataclass
class AgencyExtraction:
    agency: OdooAgency
    sources: dict[str, FieldEvidence] = field(default_factory=dict)

    @property
    def filled_fields(self) -> list[str]:
        return list(self.sources)

    def as_dict(self) -> dict[str, Any]:
        return {
            "fields": {k: v.as_dict() for k, v in self.sources.items()},
            "filled": len(self.sources),
        }


@dataclass
class _DocView:
    order: int
    doc: ParsedDoc
    name: str
    text: str
    flat: str
    types: set[str]
    pages: dict[int, str]

    def page_of(self, snippet: str) -> int | None:
        key = flat_text(snippet)[:80]
        if not key:
            return None
        for page_no in sorted(self.pages):
            if key in flat_text(self.pages[page_no]):
                return page_no
        return None


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

_DATE_RE = re.compile(r"\b(\d{1,2}[/-]\d{1,2}[/-]\d{4}|\d{4}-\d{2}-\d{2})\b")
_MRZ_DATE_RE = re.compile(r"\d{6}[MF](\d{6})")


def parse_date(raw: str) -> date | None:
    """Parse the date formats commonly found on UAE documents."""
    if isinstance(raw, date):
        return raw
    s = str(raw).strip()
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def parse_mrz_date(raw: str) -> date | None:
    """Decode a six-digit YYMMDD MRZ date (e.g. 350717 -> 2035-07-17)."""
    s = str(raw).strip()
    if not re.fullmatch(r"\d{6}", s):
        return None
    yy, mm, dd = int(s[:2]), int(s[2:4]), int(s[4:])
    if not 1 <= mm <= 12 or not 1 <= dd <= 31:
        return None
    try:
        return date(2000 + yy if yy <= 50 else 1900 + yy, mm, dd)
    except ValueError:
        return None


def _clean_name(value: str) -> str:
    value = re.sub(r"\s+", " ", value).strip(" .,:;-/|")
    return value


def _title(value: str) -> str:
    out: list[str] = []
    for word in _clean_name(value).split():
        if re.fullmatch(r"(?:[A-Za-z]\.){2,}[A-Za-z]?|[A-Z]{2,}", word):
            out.append(word.upper())  # keep acronyms such as L.L.C / LLC / SWIFT codes
        else:
            out.append(word[:1].upper() + word[1:].lower())
    return " ".join(out)


def _deduplicate_extracted_text(text: str) -> str:
    """Remove repeated patterns in text (e.g., 'ABC ABC' -> 'ABC')."""
    words = text.split()
    if len(words) <= 1:
        return text

    # Check for repeated consecutive words at the end: "ABC DEF ABC DEF" -> "ABC DEF"
    for chunk_len in range(len(words) // 2, 0, -1):
        first_chunk = words[:chunk_len]
        second_chunk = words[chunk_len : chunk_len * 2]
        if len(second_chunk) == chunk_len and first_chunk == second_chunk:
            return " ".join(first_chunk)

    # Check if entire second half repeats first half (case-insensitive)
    mid = len(words) // 2
    if mid > 0:
        first = " ".join(words[:mid])
        second = " ".join(words[mid:])
        if first and second and re.sub(r"\s+", " ", first).lower() == re.sub(r"\s+", " ", second).lower():
            return first

    return text


def _clean_extracted_value(field: str, value: Any) -> Any:
    """Clean extracted values to remove OCR artifacts and placeholder text."""
    if value is None or isinstance(value, date):
        return value

    raw = str(value).strip()
    if not raw:
        return None

    # Reject obvious artifacts
    if raw in {"?", "-", "—", "N/A", "n/a"}:
        return None

    # Deduplicate repeated text patterns
    raw = _deduplicate_extracted_text(raw)

    # For address field, strip embedded email addresses and phone numbers
    if field == "address":
        # Remove email pattern
        raw = re.sub(r"\s*[,]?\s*[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\s*[,]?\s*", " ", raw)
        # Remove phone patterns
        raw = re.sub(r"\s*\+?971[\s\-]?\d{2,3}[\s\-]?\d{3,4}[\s\-]?\d{4}\s*", " ", raw)
        raw = re.sub(r"\s*0[1-9][\s\-]?\d{3}[\s\-]?\d{4,5}\s*", " ", raw)
        # Collapse duplicate spaces and clean up
        lines = [re.sub(r"\s+", " ", ln).strip(" ,") for ln in raw.splitlines() if ln.strip()]
        return ", ".join(lines) if lines else None

    # For name fields, reject truncated values
    if field in {"full_name", "bank_account_name", "authorized_person"}:
        if raw.endswith("...") or raw.endswith("…"):
            return None
        return raw

    # For bank_branch, reject placeholder patterns
    if field == "bank_branch":
        if re.match(r"^(?:BANK\s+NAME|BRANCH)\s+(?:BANK\s+)?BRANCH\b", raw, re.I):
            return None
        return raw

    return raw


def _valid_date(value: date | None) -> bool:
    return value is not None


_COMPANY_MARKERS = re.compile(
    r"\b(?:L\.?L\.?C|W\.?L\.?L|FZE|DMCC|REAL ESTATE|BROKERAGE|COMPANY|TRADING|PROPERTIES)\b", _I
)
_NAME_STOPWORDS = re.compile(
    r"\b(?:UNITED|ARAB|EMIRATES|INDIA|INDIAN|PASSPORT|CARD|NAME|DATE|NUMBER|ADDRESS|"
    r"BROKER|AUTHORI[sz]ED|SIGNATORY|OWNER|MANAGER|DIRECTOR|REGISTRATION|CERTIFICATE|"
    r"AGREEMENT|MEMORANDUM|ASSOCIATION|ACTIVITY|BUSINESS|DEPARTMENT|TAX|FEDERAL|"
    r"AUTHORITY|DUBAI|ISLAMIC|BANK|SWIFT|IBAN|BRANCH|OFFICE|STREET|BUILDING|MOBILE|"
    r"NATIONALITY|DESIGNATION|EMAIL|PHONE|COUNTRY|CITY|TRADE|LICENSE|LICENCE|"
    r"RERA|BRN|VAT|LEGAL|ENGLISH|ARABIC|REGISTERED|CONTACT|METROPOLIS|MARASI|"
    r"SHAREHOLDER|PARTNER|LEGAL|GUARDIAN|FATHER|MOTHER|PLACE|ISSUE|SEX|HEIGHT|"
    r"OCCUPATION|EMPLOYER|LAND|OPERATIONS|EXPIRY|EXPIRATION|ISSUE|FORM|AGENCY|"
    r"COMPANY|DETAILS|LIMITED|SINGLE|NO)\b",
    _I,
)
_STRONG_COMPANY_MARKER = re.compile(
    r"(?:L\.?L\.?C|LLC|WLL|FZE|DMCC|REAL ESTATE|BROKERAGE|PROPERTIES|TRADING)", _I
)
_COMPANY_TAIL = re.compile(
    r"\s+(?:LICENSE|LICENCE|DETAILS|NO\.?|NUMBER|NAME|ADDRESS|DATE|ACTIVITY|"
    r"REGISTRATION|CERTIFICATE|COMPANY|NAME|VALUE|TERMS)\b.*$",
    _I,
)


def _views(docs: list[ParsedDoc]) -> list[_DocView]:
    out: list[_DocView] = []
    for i, doc in enumerate(docs):
        text = doc_text(doc)
        if not text.strip():
            continue
        out.append(
            _DocView(
                order=i,
                doc=doc,
                name=Path(doc.path).name,
                text=text,
                flat=flat_text(text),
                types=classify_doc(doc),
                pages=doc_pages(doc),
            )
        )
    return out


def _pick(
    views: Iterable[_DocView],
    patterns: Iterable[str],
    *,
    prefer: Iterable[str] = (),
    transform: Callable[[str], Any] | None = None,
    validator: Callable[[Any], bool] | None = None,
    group: int = 1,
    flags: int = _I,
    field_name: str = "",
) -> tuple[Any, _DocView, str] | None:
    """First pattern match, preferring documents of certain types.

    Falls back to screenshot-optimized patterns for screenshot documents
    when standard patterns don't match.
    """
    preferred_list = list(prefer)

    def rank(view: _DocView) -> tuple[int, int, int]:
        hits = [i for i, t in enumerate(preferred_list) if t in view.types]
        return (0 if hits else 1, min(hits) if hits else len(preferred_list), view.order)

    views_list = sorted(views, key=rank)

    # Try standard patterns first
    for view in views_list:
        for pattern in patterns:
            try:
                match = re.search(pattern, view.flat, flags)
            except re.error:
                continue
            if not match:
                continue
            raw = match.group(group).strip()
            value = transform(raw) if transform else raw
            if value is None or value == "" or (validator and not validator(value)):
                continue
            return value, view, match.group(0)

    # Fallback: Try screenshot-optimized patterns for image/screenshot documents
    # Screenshots won't be classified as "screenshot" type, so detect by heuristics
    if field_name:
        for view in views_list:
            # Detect screenshot/image documents by:
            # 1. File extension (.png, .jpg, .jpeg, etc.)
            # 2. Filename contains "screenshot", "screen", "odoo", "form", etc.
            # 3. Document characteristics: short text, informal structure
            is_image_file = view.name.lower().endswith(('.png', '.jpg', '.jpeg', '.bmp', '.gif', '.webp'))
            has_form_markers = any(x in view.name.lower() for x in ['screenshot', 'screen', 'odoo', 'form', 'image', 'capture'])
            is_agency_form = 'agency_registration_form' in view.types
            is_informal_doc = any(x in view.types for x in ['poa', 'passport', 'emirates_id', 'moa_mou'])

            # Try screenshot patterns on: images, forms, informal docs, or any document as fallback
            if is_image_file or has_form_markers or is_agency_form or is_informal_doc or True:
                try:
                    value = extract_field_from_screenshot(field_name, view.text)
                    if value and (not validator or validator(value)):
                        # Apply transform if provided
                        if transform:
                            value = transform(value)
                        if value:
                            return value, view, value[:100]
                except Exception:
                    continue

    # Final fallback: Try ultra-aggressive patterns on ALL views
    # This is the last resort - will match almost anything that looks like the field
    if field_name:
        for view in views_list:
            try:
                value = extract_field_ultra_aggressive(field_name, view.text)
                if value and (not validator or validator(value)):
                    # Apply transform if provided
                    if transform:
                        value = transform(value)
                    if value:
                        return value, view, value[:100]
            except Exception:
                continue

    return None


def _dates_in(view: _DocView) -> list[tuple[date, str]]:
    """Return ``(date, snippet as printed in the document)`` pairs."""
    values: list[tuple[date, str]] = []
    for match in _DATE_RE.finditer(view.flat):
        parsed = parse_date(match.group(1))
        if parsed:
            values.append((parsed, match.group(1)))
    for match in _MRZ_DATE_RE.finditer(view.flat):
        parsed = parse_mrz_date(match.group(1))
        if parsed:
            values.append((parsed, match.group(0)[-6:]))
    return values


# ---------------------------------------------------------------------------
# individual fields
# ---------------------------------------------------------------------------


def _company_name(views: list[_DocView], prefer: tuple[str, ...] = ()) -> tuple[str, _DocView, str] | None:
    """Find the company name even when form labels precede it on the page."""
    word_re = re.compile(r"\b([A-Z][A-Z0-9&.,'\-]*)\b")
    date_or_number = re.compile(r"\d{1,2}/\d{1,2}/\d{4}|^\d+$")
    counts: Counter[str] = Counter()
    origin: dict[str, tuple[_DocView, str]] = {}
    for view in views:
        words = [m.group(1) for m in word_re.finditer(view.flat)]
        for index, word in enumerate(words):
            if _NAME_STOPWORDS.search(word):
                continue
            tokens = [word]
            for next_word in words[index + 1:]:
                if _NAME_STOPWORDS.search(next_word) or date_or_number.search(next_word):
                    break
                tokens.append(next_word)
                if len(tokens) >= 8:
                    break
            candidate = _clean_name(" ".join(tokens))
            if not _STRONG_COMPANY_MARKER.search(candidate) or _NAME_STOPWORDS.search(candidate):
                continue
            candidate = _clean_name(_COMPANY_TAIL.sub("", candidate))
            if len(candidate.split()) < 2:
                continue
            counts[candidate] += 1
            origin.setdefault(candidate, (view, " ".join(tokens)))
    if not counts:
        # Fall back to a labelled value in the registration form / licence.
        return _pick(
            views,
            [r"(?:COMPANY NAME|BUSINESS NAME|LEGAL NAME[^:]*)[: ]{1,3}([A-Z][A-Z0-9&.,'\- ]{5,80}?)(?=\s+(?:TRADE|LICENSE|EXPIRY|CITY|COUNTRY|RERA|REGISTRATION)\b)"],
            prefer=prefer or ("agency_registration_form", "trade_license", "vat_certificate"),
            transform=_title,
        )
    best = max(counts, key=lambda name: (counts[name], len(name)))
    view, snippet = origin[best]
    return _title(best), view, snippet


def _person_name(views: list[_DocView], prefer: tuple[str, ...] = ()) -> tuple[str, _DocView, str] | None:
    """Pick the signatory's full name from ID / broker / registration docs."""
    id_views = [v for v in views if v.types & {"passport", "emirates_id", "rera_card", "agency_registration_form", "moa_mou"}] or views
    # Filter by preferred doc types if specified
    if prefer:
        id_views = [v for v in id_views if any(t in v.types for t in prefer)] or id_views
    caps = re.compile(r"\b([A-Z][A-Z ]{3,80})\b")
    mixed = re.compile(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,6})\b")

    # Anchor on the first name given in the registration form when possible.
    first: str | None = None
    for view in id_views:
        if "agency_registration_form" in view.types:
            m = re.search(r"(?:AUTHORI[sz]ED SIGNATORY|NAME)[^:]{0,120}?([A-Z][a-z]+)\s+[A-Z][a-z]+", view.flat, _I)
            if m:
                first = m.group(1).lower()
                break
        m = re.search(r"Name\s*:\s*([A-Z][a-z]+)\s+[A-Z][a-z]+", view.flat, _I)
        if m:
            first = m.group(1).lower()
            break

    candidates: Counter[str] = Counter()
    origin: dict[str, tuple[_DocView, str]] = {}
    for view in id_views:
        for pattern in (caps, mixed):
            for match in pattern.finditer(view.flat):
                name = _clean_name(match.group(1))
                tokens = name.split()
                if not 2 <= len(tokens) <= 7 or _NAME_STOPWORDS.search(name):
                    continue
                if first and tokens[0].lower() != first:
                    continue
                key = " ".join(w.upper() for w in tokens)
                candidates[key] += 1
                origin.setdefault(key, (view, match.group(0)))
    if not candidates:
        return None
    best = max(candidates, key=lambda name: (len(name.split()), candidates[name]))
    view, snippet = origin[best]
    return _title(best), view, snippet


def _address(views: list[_DocView], prefer: tuple[str, ...] = ()) -> tuple[str, _DocView, str] | None:
    """Join the address lines of the registration form / VAT certificate."""
    line_re = re.compile(
        r"(?:OFFICE NO\.|UNIT |MARASI DRIVE|BUSINESS BAY|METROPOLIS|PLOT NO|PO BOX|"
        r"STREET|BUILDING NAME|MAILING ADDRESS)",
        _I,
    )
    # Filter by preferred doc types if specified
    if prefer:
        filtered_views = [v for v in views if any(t in v.types for t in prefer)]
        views = filtered_views or views

    for view in sorted(views, key=lambda v: (0 if v.types & {"agency_registration_form", "vat_certificate", "trade_license"} else 1, v.order)):
        lines = [line.strip(" |") for line in view.text.splitlines() if line.strip()]
        chosen: list[str] = []
        for line in lines:
            if line_re.search(line) and not re.fullmatch(r"[\W\d]+", line):
                value = re.sub(r"\b(?:EMAIL ADDRESS|TELEPHONE NO\.?|CITY|COUNTRY|PO BOX|OFFICE NUMBER/FLOOR|STREET/AREA|BUILDING NAME|MAILING ADDRESS)\b", "", line, flags=_I)
                value = re.sub(r"\+?971[\d\s\-]+", "", value).strip(" :,-")
                if len(value) >= 4 and value not in chosen:
                    chosen.append(value)
        if chosen:
            # Keep one verbatim line as the snippet so the page can be located.
            return ", ".join(chosen[:5]), view, chosen[0]
    return None


def _extract(views: list[_DocView], field_routing: dict[str, Any] | None = None) -> AgencyExtraction:
    values: dict[str, Any] = {}
    sources: dict[str, FieldEvidence] = {}

    def put(field: str, result: tuple[Any, _DocView, str] | None) -> None:
        if not result:
            return
        value, view, snippet = result
        # Clean extracted values to remove OCR artifacts and cross-contamination
        cleaned = _clean_extracted_value(field, value)
        if cleaned is None:
            return
        values[field] = cleaned
        sources[field] = FieldEvidence(cleaned, view.name, view.page_of(snippet), snippet)

    # Get routing config for preferred doc types per field
    def get_preferred_docs(field: str) -> tuple[str, ...]:
        if field_routing and field in field_routing:
            return tuple(field_routing[field].get("extract_from", []))
        return ()

    put("full_name", _company_name(views, prefer=get_preferred_docs("full_name")))
    put("authorized_person", _person_name(views, prefer=get_preferred_docs("authorized_person")))

    put("address", _address(views, prefer=get_preferred_docs("address")))

    put(
        "trade_license_no",
        _pick(
            views,
            [
                r"(?:TRADE\s+)?LICEN[sc]E\s*(?:NO\.?|NUMBER)\s*[:#]?\s*(?:\S+\s+){0,8}?(\d{6,10})\b",
                r"\b(\d{7})\b",
            ],
            prefer=get_preferred_docs("trade_license_no") or ("trade_license", "agency_registration_form", "vat_certificate"),
            field_name="trade_license",
        ),
    )
    put("vat", _pick(views, [r"\b(\d{15})\b"], prefer=get_preferred_docs("vat") or ("vat_certificate", "agency_registration_form"), field_name="vat"))
    put(
        "iban",
        _pick(
            views,
            [r"\b(AE\s?\d{20,24})\b"],
            prefer=get_preferred_docs("iban") or ("bank_letter", "agency_registration_form"),
            transform=lambda s: re.sub(r"\s+", "", s).upper(),
            field_name="iban",
        ),
    )
    put(
        "bank_account_no",
        _pick(
            views,
            [
                r"(?:BANK ACCOUNT NO\.?|ACCOUNT NO\.?|ACCOUNT NUMBER|A/C NO\.?)\s*[:#]?\s*(?:\S+\s+){0,8}?(\d{6,18})\b",
                r"ACCOUNT (?:WITH IBAN )?(?:US )?NUMBER\s+(\d{6,18})\b",
            ],
            prefer=get_preferred_docs("bank_account_no") or ("agency_registration_form", "bank_letter"),
            field_name="bank_account_no",
        ),
    )
    put(
        "bank_name",
        _pick(
            views,
            [
                # More flexible: match bank names with known patterns
                r"(?:BANK\s+NAME)[:\s]+([A-Z][A-Za-z\s&]+?)(?=\n|BANK ACCOUNT|$)",
                # Bank name with any structure (not just ending with "Bank")
                r"\b((?:COMMERCIAL|EMIRATES|FIRST|DUBAI|ABU|RAK|MASHREQ)\s+(?:BANK|Islamic\s+Bank|NBD)(?:\s+(?:OF|&)\s+[A-Z][A-Za-z]+)?)\b",
                # Generic bank names
                r"\b([A-Z][A-Za-z]{1,}(?:\s+[A-Z][A-Za-z]*){0,5}\s+(?:Bank|BANK|PJSC|NBD|FAB|ADIB))\b",
            ],
            prefer=get_preferred_docs("bank_name") or ("bank_letter", "agency_registration_form"),
            flags=0,
            transform=lambda s: _title(re.sub(r"^(?:we|from|bank)\s+", "", s.strip(), flags=_I)),
            validator=lambda s: len(s.split()) >= 2 and not re.match(r"^(?:ACCOUNT|NAME|IBAN|BRANCH)\b", s, _I),
            field_name="bank_name",
        ),
    )
    put(
        "bank_branch",
        _pick(
            views,
            [r"\b([A-Z][A-Za-z]*(?:\s+[A-Z][A-Za-z]*){0,5}\s+BRANCH)\b"],
            prefer=get_preferred_docs("bank_branch") or ("bank_letter", "agency_registration_form"),
            transform=_title,
            field_name="bank_branch",
        ),
    )
    put("swift", _pick(views, [r"\b([A-Z]{4}AE[A-Z0-9]{2,6})\b"], prefer=get_preferred_docs("swift") or ("bank_letter", "agency_registration_form"), transform=str.upper, field_name="swift"))
    put(
        "bank_account_name",
        _pick(
            views,
            [
                # With label - flexible for newlines and spacing
                r"(?:BANK\s+)?ACCOUNT\s+NAME[:\s\n]+([A-Z][A-Za-z0-9&.,'\-\s]{5,100})(?=\n|ACCOUNT|IBAN|$)",
                # Before account number on same/next line
                r"([A-Z][A-Za-z0-9&.,'\-\s]{8,100}?)\s*(?:\n?\s*)?(?:ACCOUNT\s+)?(?:NO\.?|NUMBER|A/C|IBAN)\s*[:\s]*\d",
                # Fallback: any line with capitals followed by account number
                r"^([A-Z][A-Za-z0-9&.,'\-\s]{8,100})$\s*(?:ACCOUNT|NO\.?|NUMBER)",
            ],
            prefer=get_preferred_docs("bank_account_name") or ("agency_registration_form", "bank_letter"),
            transform=_title,
            validator=lambda s: not re.search(
                r"\b(?:ACCOUNT|NAME|NO\.?|BANK|BRANCH|MAILING|ADDRESS|CITY|DETAILS)\b", s, _I
            ),
            field_name="bank_account_name",
        ),
    )
    if "bank_account_name" not in values and "full_name" in sources:
        evidence = sources["full_name"]
        values["bank_account_name"] = evidence.value
        sources["bank_account_name"] = FieldEvidence(evidence.value, evidence.doc, evidence.page, evidence.snippet)
    put(
        "emirate",
        _pick(
            views,
            [
                r"\b(DUBAI|SHARJAH|AJMAN|FUJAIRAH|RAS[ _-]?AL[ _-]?KHAIMAH|UMM[ _-]?AL[ _-]?QUWAIN)\b",
                r"\b(ABU[ _-]?DHABI)\b(?!\s+ISLAMIC\s+BANK)",
            ],
            prefer=get_preferred_docs("emirate") or ("emirates_id", "agency_registration_form", "trade_license", "vat_certificate"),
            transform=lambda s: re.sub(r"[\s-]+", "_", s.upper()),
            field_name="emirate",
        ),
    )
    put(
        "trade_license_expiry",
        _pick(
            views,
            [r"(?:EXPIRY|EXPIRATION)\s*(?:DATE)?\s*[/:]?\s*(?:\S+\s+){0,6}?(\d{1,2}/\d{1,2}/\d{4})"],
            prefer=get_preferred_docs("trade_license_expiry") or ("trade_license", "agency_registration_form", "rera_certificate"),
            transform=parse_date,
            validator=_valid_date,
            field_name="trade_license_expiry",
        ),
    )
    put(
        "rera_expiry",
        _pick(
            views,
            [r"(?:EXPIRY|EXPIRATION)\s*(?:DATE)?\s*[/:]?\s*(?:\S+\s+){0,6}?(\d{1,2}/\d{1,2}/\d{4})"],
            prefer=get_preferred_docs("rera_expiry") or ("rera_certificate", "agency_registration_form", "rera_card"),
            transform=parse_date,
            validator=_valid_date,
            field_name="rera_expiry",
        ),
    )
    put(
        "rera_no",
        _pick(
            views,
            [r"RERA\s*(?:NO\.?|NUMBER|CERTIFICATION NO\.?)\s*[:#]?\s*(?:\S+\s+){0,4}?(\d{4,12})\b"],
            prefer=get_preferred_docs("rera_no") or ("agency_registration_form", "rera_card", "rera_certificate"),
            field_name="rera_no",
        ),
    )
    put(
        "brn_no",
        _pick(
            views,
            [
                r"BRN\s*(?:NO\.?|NUMBER)?\s*[:#]?\s*(?:\S+\s+){0,4}?(\d{4,10})\b",
                r"CARD\s*(?:NO\.?|NUMBER)\s*[:#]?\s*(?:\S+\s+){0,4}?(\d{4,10})\b",
            ],
            prefer=get_preferred_docs("brn_no") or ("rera_card", "agency_registration_form"),
            field_name="brn_no",
        ),
    )
    put(
        "brn_expiry",
        _pick(
            views,
            [r"(?:EXPIRY|EXPIRATION)\s*(?:DATE)?\s*[/:]?\s*(?:\S+\s+){0,6}?(\d{1,2}/\d{1,2}/\d{4})"],
            prefer=get_preferred_docs("brn_expiry") or ("rera_card", "agency_registration_form"),
            transform=parse_date,
            validator=_valid_date,
            field_name="brn_expiry",
        ),
    )
    put(
        "position",
        _pick(
            views,
            [
                r"(?:DESIGNATION|TITLE|POSITION)\b(?:\s+\S+){0,10}?\s\b(OWNER|MANAGER|PARTNER|DIRECTOR)\b",
                r"\b(OWNER|MANAGER|PARTNER|DIRECTOR|SALES MANAGER)\b",
                r"\b(AUTHORI[sz]ED SIGNATORY)\b",
            ],
            prefer=get_preferred_docs("position") or ("agency_registration_form", "moa_mou"),
            transform=lambda s: re.sub(r"[\s]+", "_", s.upper()).replace("SALES_MANAGER", "MANAGER"),
            field_name="position",
        ),
    )

    # Signatory ID expiry: the document expiry is the furthest date on an ID page.
    id_views = [v for v in views if v.types & {"passport", "emirates_id"}]
    best: tuple[date, str, _DocView] | None = None
    for view in id_views:
        for parsed, snippet in _dates_in(view):
            if parsed > date.today() and (best is None or parsed > best[0]):
                best = (parsed, snippet, view)

    return AgencyExtraction(agency=OdooAgency(**values), sources=sources)


# ---------------------------------------------------------------------------
# public API
# ---------------------------------------------------------------------------


def extract_agency(docs: list[ParsedDoc]) -> AgencyExtraction:
    """Extract agency fields from parsed documents with source provenance."""
    checklist = load_checklist()
    field_routing = checklist.get("field_routing")
    return _extract(_views(docs), field_routing=field_routing)


def merge_agency(
    base: OdooAgency | None,
    extracted: OdooAgency,
    *,
    overwrite: bool = False,
) -> OdooAgency:
    """Merge extracted values into an existing record.

    Manually entered values win by default; pass ``overwrite=True`` to let
    extracted values replace them.
    """
    data = base.model_dump() if base else {}
    for key, value in extracted.model_dump().items():
        if value is None or (not overwrite and data.get(key) not in (None, "")):
            continue
        data[key] = value
    return OdooAgency(**data)
