from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from bv.core.errors import IntakeError
from bv.core.models import OdooAgency, ParsedDoc, _parse_ddmmyyyy
from bv.core.text import doc_text
from bv.extract.agency import AgencyExtraction, FieldEvidence
from bv.extract.llm import LLMClient
from bv.parse.ocr import parse_image_file


class OdooScreenSchema(BaseModel):
    full_name: str | None = None
    address: str | None = None
    vat: str | None = None
    trade_license_no: str | None = None
    trade_license_expiry: str | None = None
    brn_no: str | None = None
    brn_expiry: str | None = None
    rera_no: str | None = None
    rera_expiry: str | None = None
    authorized_person: str | None = None
    position: str | None = None
    bank_name: str | None = None
    bank_account_name: str | None = None
    bank_account_no: str | None = None
    iban: str | None = None
    bank_branch: str | None = None
    swift: str | None = None
    emirate: str | None = None


@dataclass
class ScreenIntakeResult:
    agency: OdooAgency
    extraction: AgencyExtraction
    texts: list[dict[str, str]]


# Canonical UAE emirate names mapped to OdooAgency enum values.
_EMIRATE_ALIASES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bdubai\b", re.I), "DUBAI"),
    (re.compile(r"\babu[\s_-]*dhabi\b", re.I), "ABU_DHABI"),
    (re.compile(r"\bras[\s_-]*al[\s_-]*khaimah\b|\brak\b", re.I), "RAS_AL_KHAIMAH"),
    (re.compile(r"\bsharjah\b", re.I), "SHARJAH"),
    (re.compile(r"\bajman\b", re.I), "AJMAN"),
    (re.compile(r"\bumm[\s_-]*al[\s_-]*quwain\b|\buaq\b", re.I), "UMM_AL_QUWAIN"),
    (re.compile(r"\bfujairah\b", re.I), "FUJAIRAH"),
]

# Known Odoo Agency Agreement labels mapped to target OdooAgency fields (or None for
# non-target labels/headers that still act as spatial column/row boundaries).
_LABEL_MAP: dict[str, str | None] = {
    # Target 18 fields
    "full name": "full_name",
    "agency name": "full_name",
    "company name": "full_name",
    "address": "address",
    "office address": "address",
    "registered address": "address",
    "vat": "vat",
    "vat no": "vat",
    "vat number": "vat",
    "trn": "vat",
    "tax registration number": "vat",
    "trade/company license no": "trade_license_no",
    "trade / company license no": "trade_license_no",
    "trade license no": "trade_license_no",
    "trade license number": "trade_license_no",
    "company license no": "trade_license_no",
    "license no": "trade_license_no",
    "trade/license expiry date": "trade_license_expiry",
    "trade / license expiry date": "trade_license_expiry",
    "trade license expiry date": "trade_license_expiry",
    "trade license expiry": "trade_license_expiry",
    "license expiry date": "trade_license_expiry",
    "brn number": "brn_no",
    "brn no": "brn_no",
    "brn": "brn_no",
    "brn expiry date": "brn_expiry",
    "brn expiry": "brn_expiry",
    "trade/rera certification no": "rera_no",
    "trade / rera certification no": "rera_no",
    "rera certification no": "rera_no",
    "rera no": "rera_no",
    "rera number": "rera_no",
    "orn": "rera_no",
    "rera certification expiry date": "rera_expiry",
    "rera certification expiry": "rera_expiry",
    "rera expiry date": "rera_expiry",
    "rera expiry": "rera_expiry",
    "rera certification": "rera_expiry",  # clipped label at bottom of screen with date value
    "authorized person name": "authorized_person",
    "authorised person name": "authorized_person",
    "authorized person": "authorized_person",
    "authorised person": "authorized_person",
    "authorized signatory": "authorized_person",
    "signatory name": "authorized_person",
    "position": "position",
    "designation": "position",
    "bank name": "bank_name",
    "bank account name": "bank_account_name",
    "account name": "bank_account_name",
    "beneficiary name": "bank_account_name",
    "account no": "bank_account_no",
    "account number": "bank_account_no",
    "bank account no": "bank_account_no",
    "bank account number": "bank_account_no",
    "iban": "iban",
    "iban no": "iban",
    "iban number": "iban",
    "branch name/address": "bank_branch",
    "branch name / address": "bank_branch",
    "bank branch": "bank_branch",
    "branch name": "bank_branch",
    "branch address": "bank_branch",
    "branch": "bank_branch",
    "swift code": "swift",
    "swift": "swift",
    "bic": "swift",
    "emirate": "emirate",
    "bank city": "emirate",
    # Non-target Odoo labels & section headers (boundaries so we don't bleed into them)
    "registration tags": None,
    "agency account manager": None,
    "sales person": None,
    "contact details": None,
    "contact type": None,
    "agent name": "_agent_name_fallback",
    "agreement details": None,
    "date of registration": None,
    "expiration date of registration": None,
    "agreement sent date": None,
    "company": None,
    "team": None,
    "contract details": None,
    "agreement status": None,
    "broker contact details": None,
    "phone": None,
    "email": None,
    "alternative email": None,
    "owner / authorized signatory nationality": None,
    "owner/authorized signatory nationality": None,
    "accounts email address": None,
    "broker name": None,
    "agent broker card": None,
    "agent email address": None,
    "agent contact number": None,
    "wa group": None,
    "owner authorized signatory doc expiration": None,
    "broker files": None,
    "broker registration form": None,
    "broker registration form (signed)": None,
    "broker bank details": None,
    "currency": None,
    "bank country": None,
}

# Sorted longest-first for prefix matching when a span merges label + value.
_SORTED_LABELS = sorted(_LABEL_MAP.keys(), key=len, reverse=True)

_MULTILINE_VALUE_FIELDS = {"address", "authorized_person", "bank_account_name", "bank_branch", "full_name"}
_DATE_FIELDS = {"trade_license_expiry", "brn_expiry", "rera_expiry"}
_COMPANY_RE = re.compile(
    r"\b(?:llc|l\.l\.c|fz-llc|fzco|est|real\s+estate|properties|brokerage|brokers|homes|group|ventures|capital|holdings)\b",
    re.I,
)


def _normalize_label(text: str) -> str:
    s = text.strip()
    # Strip Odoo's circular '?' help tooltip icon (OCR may read it as ?, (?), ©, @, :, *, trailing 2)
    s = re.sub(r"[\s]*(?:\(\?\)|[?:©*@]+|\.{2,})+\s*$", "", s)
    s = re.sub(r"\s+", " ", s).strip().lower()
    return s


def _match_exact_label(text: str) -> tuple[bool, str | None]:
    """Return (is_known_label, target_field_or_None)."""
    norm = _normalize_label(text)
    if norm in _LABEL_MAP:
        return True, _LABEL_MAP[norm]
    return False, None


def _split_inline_label_value(text: str) -> tuple[str | None, str] | None:
    """If a single line/span starts with 'Known Label ? Value', split them."""
    raw = text.strip()
    if not raw:
        return None
    # Explicit separator like '?' or ':' — only when the text before it is itself a known label.
    # "Authorized Person Name ?" is a label (the '?' is Odoo's help icon), not "label + value".
    m = re.match(r"^(.+?)\s*(?:\(\?\)|[?:])\s+(.+)$", raw)
    if m and _match_exact_label(m.group(1))[0]:
        return _LABEL_MAP[_normalize_label(m.group(1))], m.group(2).strip()
    # Prefix match without separator. Skip when the whole line is itself a known label,
    # otherwise "Authorized Person Name ?" splits as label "authorized person" + value "Name ?".
    if _match_exact_label(raw)[0]:
        return None
    lowered = re.sub(r"\s+", " ", raw).lower()
    for lbl in _SORTED_LABELS:
        if lowered.startswith(lbl + " "):
            rest = raw[len(lbl) :].lstrip(" ?:©*-\t")
            if rest:
                return _LABEL_MAP[lbl], rest.strip()
    return None


def _normalize_emirate(value: str | None) -> str | None:
    if not value:
        return None
    for pat, code in _EMIRATE_ALIASES:
        if pat.search(value):
            return code
    return None


def _deduplicate_text(text: str) -> str:
    """Remove repeated patterns in text (e.g., 'ABC ABC' -> 'ABC', 'ABC DEF ABC DEF' -> 'ABC DEF')."""
    words = text.split()
    if len(words) <= 1:
        return text

    # Check for repeated consecutive words at the end: "ABC DEF ABC DEF" -> "ABC DEF"
    for chunk_len in range(len(words) // 2, 0, -1):
        first_chunk = words[:chunk_len]
        second_chunk = words[chunk_len : chunk_len * 2]
        if len(second_chunk) == chunk_len and first_chunk == second_chunk:
            # Found exact repetition; return just the first occurrence
            return " ".join(first_chunk)

    # Check if entire second half repeats first half (case-insensitive)
    mid = len(words) // 2
    if mid > 0:
        first = " ".join(words[:mid])
        second = " ".join(words[mid:])
        if first and second and _normalize_label(first) == _normalize_label(second):
            return first

    return text


def _clean_field_value(field: str, raw: str) -> str | None:
    val = re.sub(r"\s+", " ", raw).strip()
    if not val:
        return None
    # Reject obvious tooltip/placeholder artifacts or truncated breadcrumbs
    if val in {"?", "-", "—", "N/A", "n/a"}:
        return None

    # Deduplicate repeated text patterns (e.g., company name appearing twice)
    val = _deduplicate_text(val)

    # For address field, strip embedded email addresses and phone numbers
    if field == "address":
        # Remove email pattern (with optional surrounding whitespace/comma)
        val = re.sub(r"\s*[,]?\s*[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\s*[,]?\s*", " ", val)
        # Remove phone patterns (e.g., +971 XXX XXXX, 04 XXX XXXX)
        val = re.sub(r"\s*\+?971[\s\-]?\d{2,3}[\s\-]?\d{3,4}[\s\-]?\d{4}\s*", " ", val)
        val = re.sub(r"\s*0[1-9][\s\-]?\d{3}[\s\-]?\d{4,5}\s*", " ", val)
        # Preserve clean comma-joined lines; collapse duplicate spaces inside lines
        lines = [re.sub(r"\s+", " ", ln).strip(" ,") for ln in val.splitlines() if ln.strip()]
        return ", ".join(lines) if lines else None

    if field == "full_name":
        if val.endswith("...") or val.endswith("…"):
            return None
        return val

    if field == "bank_account_name":
        if val.endswith("...") or val.endswith("…"):
            return None
        return val

    if field == "bank_branch":
        # Reject placeholder text like "BANK NAME BANK BRANCH" or "BRANCH BRANCH"
        if re.match(r"^(?:BANK\s+NAME|BRANCH)\s+(?:BANK\s+)?BRANCH\b", val, re.I):
            return None
        return val

    if field in _DATE_FIELDS:
        try:
            d = _parse_ddmmyyyy(val, strict=False)
            return d.strftime("%d/%m/%Y") if isinstance(d, date) else None
        except ValueError:
            return None
    if field == "iban":
        cleaned = re.sub(r"\s+", "", val).upper()
        if re.match(r"^[A-Z]{2}\d{2}[A-Z0-9]{8,}$", cleaned):
            return cleaned
        return None
    if field == "vat":
        cleaned = re.sub(r"\s+", "", val)
        return cleaned if re.search(r"\d{5,}", cleaned) else None
    if field == "swift":
        cleaned = re.sub(r"\s+", "", val).upper()
        return cleaned if re.match(r"^[A-Z0-9]{8,11}$", cleaned) else None
    if field in {"trade_license_no", "brn_no", "rera_no", "bank_account_no"}:
        # Strip spaces only if purely numeric/code-like
        return val
    if field == "emirate":
        return _normalize_emirate(val)
    return val


@dataclass
class _BoxSpan:
    text: str
    page: int
    x1: float
    y1: float
    x2: float
    y2: float

    @property
    def y_mid(self) -> float:
        return (self.y1 + self.y2) / 2.0

    @property
    def height(self) -> float:
        return max(1.0, self.y2 - self.y1)


def _normalize_page_boxes(spans: list[dict[str, Any]], page: int) -> list[_BoxSpan]:
    raw_boxes = [s for s in spans if (s.get("page") or 1) == page and s.get("bbox") and (s.get("text") or "").strip()]
    if not raw_boxes:
        return []
    # Docling uses either TOPLEFT (t < b) or BOTTOMLEFT (t > b). Convert to top-down screen y.
    bottomleft_votes = sum(1 for s in raw_boxes if s["bbox"][1] > s["bbox"][3])
    topleft_votes = sum(1 for s in raw_boxes if s["bbox"][1] < s["bbox"][3])
    is_bottomleft = bottomleft_votes > topleft_votes

    out: list[_BoxSpan] = []
    for s in raw_boxes:
        l, t, r, b = (float(v) for v in s["bbox"])
        if is_bottomleft:
            y1, y2 = -t, -b
        else:
            y1, y2 = t, b
        if y1 > y2:
            y1, y2 = y2, y1
        x1, x2 = (l, r) if l <= r else (r, l)
        out.append(_BoxSpan(text=s["text"].strip(), page=page, x1=x1, y1=y1, x2=x2, y2=y2))
    out.sort(key=lambda b: (b.y_mid, b.x1))
    return out


def _extract_from_page_boxes(boxes: list[_BoxSpan], doc_path: str, page: int) -> list[tuple[str, str, FieldEvidence]]:
    if not boxes:
        return []

    min_x = min(b.x1 for b in boxes)
    max_x = max(b.x2 for b in boxes)
    page_w = max(1.0, max_x - min_x)
    heights = sorted(b.height for b in boxes)
    med_h = heights[len(heights) // 2] if heights else 20.0
    col_tol = max(35.0, page_w * 0.03)
    row_tol = max(10.0, med_h * 0.75)

    # First pass: handle any inline "Label ? Value" inside a single span
    results: list[tuple[str, str, FieldEvidence]] = []
    # Identify label candidates (including 2-line wrapped Odoo labels)
    used_indices: set[int] = set()
    labels: list[tuple[int, float, float, float, float, str | None, str]] = []
    # tuple: (idx, x1, y1, x2, y2, field_or_none, raw_label)

    for i, b in enumerate(boxes):
        if i in used_indices:
            continue
        split = _split_inline_label_value(b.text)
        if split is not None:
            field, val = split
            if field:
                results.append((field, val, FieldEvidence(value=val, doc=doc_path, page=page, snippet=b.text[:160])))
            labels.append((i, b.x1, b.y1, b.x2, b.y2, field, b.text))
            used_indices.add(i)
            continue

        is_lbl, field = _match_exact_label(b.text)
        if is_lbl:
            # Check if b + the span directly below it forms an even more specific label
            # (e.g. "Rera Certification" + "Expiry date ?" -> rera_expiry)
            combined_idx = None
            combined_field = field
            combined_box = b
            for j in range(i + 1, min(len(boxes), i + 15)):
                if j in used_indices:
                    continue
                nb = boxes[j]
                dy = nb.y1 - b.y2
                if -2 <= dy <= med_h * 1.8 and abs(nb.x1 - b.x1) <= col_tol:
                    ok2, f2 = _match_exact_label(f"{b.text} {nb.text}")
                    if ok2:
                        combined_idx = j
                        combined_field = f2
                        combined_box = _BoxSpan(
                            text=f"{b.text} {nb.text}",
                            page=page,
                            x1=min(b.x1, nb.x1),
                            y1=min(b.y1, nb.y1),
                            x2=max(b.x2, nb.x2),
                            y2=max(b.y2, nb.y2),
                        )
                        break
            if combined_idx is not None:
                used_indices.add(combined_idx)
            used_indices.add(i)
            labels.append((i, combined_box.x1, combined_box.y1, combined_box.x2, combined_box.y2, combined_field, combined_box.text))
            continue

        # Not a label on line 1 alone — check 2-line wrapped label (e.g. "Trade/Company" + "License No ?")
        for j in range(i + 1, min(len(boxes), i + 15)):
            if j in used_indices:
                continue
            nb = boxes[j]
            dy = nb.y1 - b.y2
            if -2 <= dy <= med_h * 1.8 and abs(nb.x1 - b.x1) <= col_tol:
                ok2, f2 = _match_exact_label(f"{b.text} {nb.text}")
                if ok2:
                    used_indices.add(i)
                    used_indices.add(j)
                    labels.append((
                        i,
                        min(b.x1, nb.x1),
                        min(b.y1, nb.y1),
                        max(b.x2, nb.x2),
                        max(b.y2, nb.y2),
                        f2,
                        f"{b.text} {nb.text}",
                    ))
                    break

    label_indices = set(used_indices)

    # For each target label, find value spans to its right (stopping at the next horizontal label).
    for _, lx1, ly1, lx2, ly2, field, raw_lbl in labels:
        if not field:
            continue

        # Horizontal boundary: nearest other label on the same row band strictly to the right
        right_bound = max_x + 10.0
        for _, ox1, oy1, _, oy2, _, _ in labels:
            if ox1 > lx2 + 5.0 and not (oy2 < ly1 - row_tol or oy1 > ly2 + row_tol):
                if ox1 < right_bound:
                    right_bound = ox1

        # Vertical boundary: nearest label below in the same column band
        bottom_bound = float("inf")
        for _, ox1, oy1, _, _, _, _ in labels:
            if oy1 > ly1 + 2.0 and (lx1 - col_tol) <= ox1 < (right_bound - 5.0):
                if oy1 < bottom_bound:
                    bottom_bound = oy1

        # Primary row value spans: y_mid overlaps [ly1 - row_tol, ly2 + row_tol] and x1 to the right of label
        row_spans = [
            b
            for idx, b in enumerate(boxes)
            if idx not in label_indices
            and b.x1 >= lx2 - 6.0
            and b.x2 <= right_bound + 6.0
            and (ly1 - row_tol) <= b.y_mid <= (ly2 + row_tol)
        ]
        if not row_spans:
            continue
        row_spans.sort(key=lambda b: (b.y_mid, b.x1))

        collected = list(row_spans)
        if field in _MULTILINE_VALUE_FIELDS and bottom_bound > ly2:
            val_x1 = min(b.x1 for b in row_spans)
            last_y2 = max(b.y2 for b in row_spans)
            x_align_tol = max(60.0, page_w * 0.045)
            cont_spans = [
                b
                for idx, b in enumerate(boxes)
                if idx not in label_indices
                and last_y2 - 2.0 < b.y_mid < bottom_bound - 2.0
                and b.x1 >= lx2 - 6.0
                and b.x2 <= right_bound + 6.0
                and abs(b.x1 - val_x1) <= x_align_tol
            ]
            # Sort and ensure gaps between continuation lines aren't huge (avoid jumping past empty space)
            cont_spans.sort(key=lambda b: (b.y_mid, b.x1))
            prev_y2 = last_y2
            for cb in cont_spans:
                if cb.y1 - prev_y2 > med_h * 3.0:
                    break
                collected.append(cb)
                prev_y2 = max(prev_y2, cb.y2)

        # Group collected spans into visual lines
        lines: list[list[_BoxSpan]] = []
        for cb in sorted(collected, key=lambda b: (b.y_mid, b.x1)):
            if not lines or abs(cb.y_mid - lines[-1][0].y_mid) > row_tol:
                lines.append([cb])
            else:
                lines[-1].append(cb)

        line_texts = [" ".join(item.text for item in sorted(ln, key=lambda b: b.x1)) for ln in lines]
        raw_val = "\n".join(line_texts) if field == "address" else " ".join(line_texts)
        snippet = f"{raw_lbl}: {' '.join(line_texts)}"[:160]
        results.append((field, raw_val, FieldEvidence(value=raw_val, doc=doc_path, page=page, snippet=snippet)))

    return results


def _extract_from_text_lines(text: str, doc_path: str, page: int = 1) -> list[tuple[str, str, FieldEvidence]]:
    """Fallback line/table parser for OCR text without reliable bounding boxes."""
    results: list[tuple[str, str, FieldEvidence]] = []
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

    i = 0
    while i < len(lines):
        line = lines[i]
        # Markdown table row: | Label | Value |
        if "|" in line:
            cells = [c.strip() for c in line.strip("|").split("|") if c.strip()]
            if len(cells) >= 2:
                for c_idx in range(len(cells) - 1):
                    is_lbl, field = _match_exact_label(cells[c_idx])
                    if is_lbl and field:
                        val = cells[c_idx + 1]
                        results.append((field, val, FieldEvidence(value=val, doc=doc_path, page=page, snippet=line[:160])))
            i += 1
            continue

        # Single line "Label ? Value"
        split = _split_inline_label_value(line)
        if split is not None:
            field, val = split
            if field:
                results.append((field, val, FieldEvidence(value=val, doc=doc_path, page=page, snippet=line[:160])))
            i += 1
            continue

        # Standalone label line followed by value line(s)
        is_lbl, field = _match_exact_label(line)
        if not is_lbl and i + 1 < len(lines):
            # Check 2-line wrapped label
            ok2, f2 = _match_exact_label(f"{line} {lines[i + 1]}")
            if ok2:
                is_lbl, field = True, f2
                i += 1

        if is_lbl and field and i + 1 < len(lines):
            next_ln = lines[i + 1]
            nxt_is_lbl, _ = _match_exact_label(next_ln)
            if not nxt_is_lbl and _split_inline_label_value(next_ln) is None:
                val_lines = [next_ln]
                j = i + 2
                if field in _MULTILINE_VALUE_FIELDS:
                    while j < len(lines):
                        cand = lines[j]
                        c_lbl, _ = _match_exact_label(cand)
                        if c_lbl or _split_inline_label_value(cand) is not None:
                            break
                        if field == "address" and len(val_lines) >= 5:
                            break
                        if field != "address" and len(val_lines) >= 2:
                            break
                        val_lines.append(cand)
                        j += 1
                raw_val = "\n".join(val_lines) if field == "address" else " ".join(val_lines)
                results.append((field, raw_val, FieldEvidence(value=raw_val, doc=doc_path, page=page, snippet=f"{line}: {' '.join(val_lines)}"[:160])))
                i = j
                continue

        i += 1

    return results


def extract_agency_from_screen_docs(docs: list[ParsedDoc]) -> AgencyExtraction:
    """Extract OdooAgency fields deterministically from OCR-parsed Odoo screenshots."""
    # Load field routing config for consistency (though screenshots are single-doc extraction)
    from bv.core.config import load_checklist
    checklist = load_checklist()
    field_routing = checklist.get("field_routing", {})

    chosen: dict[str, Any] = {}
    sources: dict[str, FieldEvidence] = {}
    agent_name_fallback: tuple[str, FieldEvidence] | None = None
    bank_city_emirate: tuple[str, FieldEvidence] | None = None

    for doc in docs:
        candidates: list[tuple[str, str, FieldEvidence]] = []
        pages = sorted({int(s.get("page") or 1) for s in doc.spans}) or [1]
        used_boxes = False
        for page in pages:
            boxes = _normalize_page_boxes(doc.spans, page)
            if boxes:
                used_boxes = True
                candidates.extend(_extract_from_page_boxes(boxes, doc.path, page))

        # Supplement with text/markdown fallback for any field not yet extracted from boxes
        text = doc_text(doc)
        if text.strip():
            text_cands = _extract_from_text_lines(text, doc.path, page=1)
            if not used_boxes:
                candidates.extend(text_cands)
            else:
                seen_fields = {f for f, _, _ in candidates}
                for f, v, ev in text_cands:
                    if f not in seen_fields:
                        candidates.append((f, v, ev))

        for field, raw_val, ev in candidates:
            if field == "_agent_name_fallback":
                cleaned_an = _clean_field_value("full_name", raw_val)
                if cleaned_an and _COMPANY_RE.search(cleaned_an) and agent_name_fallback is None:
                    agent_name_fallback = (cleaned_an, FieldEvidence(value=cleaned_an, doc=ev.doc, page=ev.page, snippet=ev.snippet))
                continue

            if field == "emirate":
                norm_em = _clean_field_value("emirate", raw_val)
                if norm_em:
                    is_explicit_emirate = ev.snippet.lower().startswith("emirate")
                    clean_ev = FieldEvidence(value=norm_em, doc=ev.doc, page=ev.page, snippet=ev.snippet)
                    if is_explicit_emirate and "emirate" not in chosen:
                        chosen["emirate"] = norm_em
                        sources["emirate"] = clean_ev
                    elif bank_city_emirate is None:
                        bank_city_emirate = (norm_em, clean_ev)
                continue

            cleaned = _clean_field_value(field, raw_val)
            if cleaned is None:
                continue

            if field not in chosen:
                chosen[field] = cleaned
                sources[field] = FieldEvidence(value=cleaned, doc=ev.doc, page=ev.page, snippet=ev.snippet)
            elif field == "address" and len(cleaned) > len(str(chosen[field])):
                # Prefer a more complete multi-line address if another screenshot had a partial view
                chosen[field] = cleaned
                sources[field] = FieldEvidence(value=cleaned, doc=ev.doc, page=ev.page, snippet=ev.snippet)

    if "full_name" not in chosen and agent_name_fallback is not None:
        chosen["full_name"] = agent_name_fallback[0]
        sources["full_name"] = agent_name_fallback[1]

    if "emirate" not in chosen:
        if bank_city_emirate is not None:
            chosen["emirate"] = bank_city_emirate[0]
            sources["emirate"] = bank_city_emirate[1]
        elif chosen.get("address"):
            inferred = _normalize_emirate(str(chosen["address"]))
            if inferred:
                chosen["emirate"] = inferred
                addr_ev = sources["address"]
                sources["emirate"] = FieldEvidence(
                    value=inferred,
                    doc=addr_ev.doc,
                    page=addr_ev.page,
                    snippet=f"Inferred from Address: {addr_ev.snippet}"[:160],
                )

    try:
        agency = OdooAgency(**chosen)
    except ValidationError as e:
        raise IntakeError(f"Invalid Odoo screen extraction: {e}") from e

    return AgencyExtraction(agency=agency, sources=sources)


def extract_odoo_screens(
    image_paths: list[str | Path],
    llm_client: LLMClient | None = None,
) -> ScreenIntakeResult:
    """Extract an OdooAgency record (with provenance & OCR text) from Odoo screenshots."""
    if not image_paths:
        raise IntakeError("No screenshot paths provided")

    resolved_paths: list[Path] = []
    for raw_path in image_paths:
        path = Path(raw_path)
        if not path.exists():
            raise IntakeError(f"Screenshot not found: {path}")
        resolved_paths.append(path)

    # Explicit LLMClient injection (e.g. unit tests or caller-provided vision LLM)
    if llm_client is not None:
        combined_data: dict[str, Any] = {}
        sources: dict[str, FieldEvidence] = {}
        prompt = (
            "Extract agency details from this Odoo screenshot. "
            "Return a JSON object containing any of these fields if present: "
            "full_name, address, vat, trade_license_no, trade_license_expiry, "
            "brn_no, brn_expiry, rera_no, rera_expiry, authorized_person, position, "
            "bank_name, bank_account_name, bank_account_no, iban, bank_branch, swift, emirate. "
            "Dates in DD/MM/YYYY. If not present, use null."
        )
        for path in resolved_paths:
            try:
                extracted = llm_client.complete_json(prompt, OdooScreenSchema)
                for k, v in extracted.model_dump().items():
                    if v is not None and combined_data.get(k) is None:
                        combined_data[k] = v
                        sources[k] = FieldEvidence(value=str(v), doc=str(path), page=1, snippet=f"{k}: {v}")
            except Exception as e:
                raise IntakeError(f"Failed to process screenshot {path}: {e}") from e
        try:
            agency = OdooAgency(**combined_data)
        except ValidationError as e:
            raise IntakeError(f"Invalid Odoo screen extraction: {e}") from e
        return ScreenIntakeResult(
            agency=agency,
            extraction=AgencyExtraction(agency=agency, sources=sources),
            texts=[],
        )

    # Default offline path: Docling OCR + deterministic Odoo form layout extraction
    parsed_docs: list[ParsedDoc] = []
    texts: list[dict[str, str]] = []
    for path in resolved_paths:
        try:
            parsed = parse_image_file(path)
        except Exception as e:
            raise IntakeError(f"Failed to OCR screenshot {path}: {e}") from e
        parsed_docs.append(parsed)
        texts.append({"name": path.name, "text": doc_text(parsed)})

    extraction = extract_agency_from_screen_docs(parsed_docs)
    return ScreenIntakeResult(agency=extraction.agency, extraction=extraction, texts=texts)


def load_odoo_screens(image_paths: list[str | Path], llm_client: LLMClient | None = None) -> OdooAgency:
    """Load an OdooAgency by extracting fields from Odoo UI screenshots."""
    return extract_odoo_screens(image_paths, llm_client=llm_client).agency
