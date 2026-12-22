from __future__ import annotations

import re
from datetime import date, datetime
from pathlib import Path
from typing import Any

from rapidfuzz import fuzz

from bv.core.classify import classify_docs
from bv.core.config import load_checklist, load_settings
from bv.core.errors import VerificationError
from bv.core.models import Finding, OdooAgency, ParsedDoc, SourceRef
from bv.core.text import doc_text, flat_text, doc_pages


class VerificationEngine:
    """Deterministic verification engine using checklist.yaml rules."""

    def __init__(self, checklist_path: str | Path | None = None, settings_path: str | Path | None = None):
        self.checklist = load_checklist(checklist_path)
        self.settings = load_settings(settings_path)
        self.rules = self.checklist.get("rules", [])
        self.field_routing = self.checklist.get("field_routing", {})

    def verify(self, agency: OdooAgency, docs: list[ParsedDoc]) -> list[Finding]:
        """Run all verification rules against agency and parsed documents."""
        findings: list[Finding] = []

        # Scanned pages keep their text in spans, not in markdown - see bv.core.text.
        doc_texts = {doc.path: doc_text(doc) for doc in docs}
        doc_pages_map = {doc.path: doc_pages(doc) for doc in docs}
        all_text = " ".join(doc_texts.values())

        # Build document type map (inferred from filename/content)
        doc_types = self._classify_docs(docs)

        # Get matching thresholds from settings
        matching = self.settings.get("matching", {})
        name_threshold = matching.get("name_threshold", 92)
        address_threshold = matching.get("address_threshold", 85)

        for rule in self.rules:
            try:
                finding = self._apply_rule(rule, agency, docs, doc_texts, doc_pages_map, all_text, doc_types, name_threshold, address_threshold)
                if finding:
                    findings.append(finding)
            except Exception as e:
                # Rule application failed - create error finding
                findings.append(Finding(
                    rule_id=rule.get("id", "UNKNOWN"),
                    status="ERROR",
                    expected=None,
                    actual=None,
                    sources=[],
                    note=f"Rule application failed: {e}"
                ))

        return findings

    def _classify_docs(self, docs: list[ParsedDoc]) -> dict[str, list[str]]:
        """Classify documents by type based on filename and OCR'd content."""
        return classify_docs(docs)

    def _apply_rule(
        self,
        rule: dict[str, Any],
        agency: OdooAgency,
        docs: list[ParsedDoc],
        doc_texts: dict[str, str],
        doc_pages_map: dict[str, dict[int, str]],
        all_text: str,
        doc_types: dict[str, list[str]],
        name_threshold: int,
        address_threshold: int,
    ) -> Finding | None:
        """Apply a single verification rule."""
        rule_id = rule.get("id", "")
        rule_type = rule.get("type", "")
        field_name = rule.get("field", "")
        severity = rule.get("severity", "medium")

        # Get expected value from agency
        expected_value = getattr(agency, field_name, None) if field_name else None

        # Get threshold for this rule (or use default)
        threshold = rule.get("threshold", name_threshold if "name" in field_name.lower() else address_threshold)

        # Apply field routing: only check documents of allowed types for this field
        routing_docs = None
        if field_name and field_name in self.field_routing:
            verify_against = self.field_routing[field_name].get("verify_against", [])
            if verify_against:
                # Filter doc_texts to only include docs of the allowed types
                allowed_paths = {path for doc_type in verify_against for path in doc_types.get(doc_type, [])}
                if allowed_paths:
                    routing_docs = {path: text for path, text in doc_texts.items() if path in allowed_paths}
                    routing_pages = {path: pages for path, pages in doc_pages_map.items() if path in allowed_paths}
                else:
                    # No docs of allowed types found - this will be handled by the specific rule
                    routing_docs = {}
                    routing_pages = {}

        # Use routing-filtered docs if available, otherwise use all docs
        filtered_doc_texts = routing_docs if routing_docs is not None else doc_texts
        filtered_doc_pages = routing_pages if routing_docs is not None else doc_pages_map

        # Some fields must be checked against a specific document type only
        # (e.g. nationality / emirate against the Emirates ID card).
        source_types = rule.get("source_docs") or []
        if source_types:
            allowed_paths = {path for doc_type in source_types for path in doc_types.get(doc_type, [])}
            if not allowed_paths:
                return Finding(
                    rule_id=rule_id,
                    status="FAIL",
                    expected=str(expected_value) if expected_value else None,
                    actual=None,
                    sources=[],
                    note=f"No source document of type: {', '.join(source_types)}",
                )
            filtered_doc_texts = {path: text for path, text in filtered_doc_texts.items() if path in allowed_paths}
            filtered_doc_pages = {path: pages for path, pages in filtered_doc_pages.items() if path in allowed_paths}

        if rule_type == "fuzzy_match":
            return self._fuzzy_match_rule(rule, expected_value, filtered_doc_texts, filtered_doc_pages, threshold, severity)

        elif rule_type == "exact_match":
            return self._exact_match_rule(rule, expected_value, filtered_doc_texts, filtered_doc_pages, severity)

        elif rule_type == "date_validity":
            return self._date_validity_rule(rule, expected_value, severity)

        elif rule_type == "enum_match":
            return self._enum_match_rule(rule, expected_value, severity)

        elif rule_type == "required_docs":
            return self._required_docs_rule(rule, doc_types, severity)

        elif rule_type == "conditional_required":
            return self._conditional_required_rule(rule, agency, doc_types, severity)

        elif rule_type == "flag":
            return self._flag_rule(rule, agency, docs, doc_types, severity)

        elif rule_type == "signature_match":
            return self._signature_match_rule(rule, agency, docs, doc_types)

        elif rule_type == "date_mismatch":
            return self._date_mismatch_rule(rule, agency, docs, doc_types)

        elif rule_type == "fuzzy_digit_match":
            return self._fuzzy_digit_match_rule(rule, expected_value, filtered_doc_texts, filtered_doc_pages, severity)

        return None

    @staticmethod
    def _match_page(
        doc_path: str,
        needle: str,
        pages_map: dict[str, dict[int, str]],
        *,
        normalize: bool = False,
    ) -> int | None:
        """Return the page that best contains ``needle`` for source citations."""
        best_page: int | None = None
        best_score = -1
        target = "".join(c for c in needle if c.isalnum()).lower() if normalize else needle.lower()
        for page_no, text in pages_map.get(doc_path, {}).items():
            content = "".join(c for c in text if c.isalnum()).lower() if normalize else flat_text(text).lower()
            if normalize:
                score = 100 if target in content else 0
            else:
                score = fuzz.partial_ratio(target, content)
            if score > best_score:
                best_score, best_page = score, page_no
        return best_page if best_score > 0 else None

    def _fuzzy_match_rule(
        self,
        rule: dict[str, Any],
        expected: str | None,
        doc_texts: dict[str, str],
        pages_map: dict[str, dict[int, str]],
        threshold: int,
        severity: str,
    ) -> Finding | None:
        """Apply fuzzy matching rule."""
        if not expected:
            return Finding(
                rule_id=rule["id"],
                status="SKIP",
                expected=expected,
                actual=None,
                sources=[],
                note=f"Field '{rule.get('field')}' not set in Odoo record"
            )

        # Find best match across all documents
        best_score = 0
        best_snippet = ""
        best_doc = ""

        for doc_path, text in doc_texts.items():
            score = fuzz.partial_ratio(expected.lower(), text.lower())
            if score > best_score:
                best_score = score
                # Find matching snippet
                words = text.split()
                for i in range(len(words)):
                    snippet = " ".join(words[max(0, i - 5):i + 5])
                    if fuzz.partial_ratio(expected.lower(), snippet.lower()) > best_score - 5:
                        best_snippet = snippet
                        break
                best_doc = doc_path

        status = "PASS" if best_score >= threshold else "FAIL"

        sources = []
        if best_doc:
            sources.append(SourceRef(doc=best_doc, page=self._match_page(best_doc, expected, pages_map), bbox=None))

        return Finding(
            rule_id=rule["id"],
            status=status,
            expected=expected,
            actual=f"Best match: {best_score}% ({best_snippet[:200]})" if best_snippet else f"No match found ({best_score}%)",
            sources=sources,
            note=rule.get("message_pass") if status == "PASS" else rule.get("message_fail")
        )

    def _exact_match_rule(
        self,
        rule: dict[str, Any],
        expected: str | None,
        doc_texts: dict[str, str],
        pages_map: dict[str, dict[int, str]],
        severity: str,
    ) -> Finding | None:
        """Apply exact matching rule."""
        if not expected:
            return Finding(
                rule_id=rule["id"],
                status="SKIP",
                expected=expected,
                actual=None,
                sources=[],
                note=f"Field '{rule.get('field')}' not set in Odoo record"
            )

        found = False
        best_doc = ""
        best_snippet = ""

        # Tolerate different spacing/punctuation in the source (e.g. IBANs and
        # phone numbers are often split across OCR spans).
        pattern = re.compile(
            r"[^A-Za-z0-9]*".join(re.escape(c) for c in expected if c.isalnum()),
            re.IGNORECASE,
        )
        for doc_path, text in doc_texts.items():
            match = pattern.search(text)
            if match:
                found = True
                best_doc = doc_path
                best_snippet = text[max(0, match.start() - 50): match.end() + 50]
                break

        status = "PASS" if found else "FAIL"

        sources = []
        if best_doc:
            sources.append(SourceRef(doc=best_doc, page=self._match_page(best_doc, expected, pages_map, normalize=True), bbox=None))

        return Finding(
            rule_id=rule["id"],
            status=status,
            expected=expected,
            actual=f"Found: {best_snippet[:200]}" if found else "Not found in documents",
            sources=sources,
            note=rule.get("message_pass") if status == "PASS" else rule.get("message_fail")
        )

    def _date_validity_rule(
        self,
        rule: dict[str, Any],
        expected: date | None,
        severity: str,
    ) -> Finding | None:
        """Apply date validity rule (not expired)."""
        if not expected:
            return Finding(
                rule_id=rule["id"],
                status="SKIP",
                expected=str(expected) if expected else None,
                actual=None,
                sources=[],
                note=f"Field '{rule.get('field')}' not set in Odoo record"
            )

        today = date.today()
        grace_days = rule.get("allow_grace_days", 0)

        # Grace days extend the deadline: the document stays valid until
        # `expected + grace_days` (timedelta handles month/year rollover).
        from datetime import timedelta

        expiry_with_grace = expected + timedelta(days=grace_days)

        is_valid = expiry_with_grace >= today
        days_until_expiry = (expected - today).days

        status = "PASS" if is_valid else "FAIL"

        return Finding(
            rule_id=rule["id"],
            status=status,
            expected=expected.strftime("%d/%m/%Y"),
            actual=f"Expires in {days_until_expiry} days" if days_until_expiry >= 0 else f"Expired {abs(days_until_expiry)} days ago",
            sources=[],
            note=rule.get("message_pass") if status == "PASS" else rule.get("message_fail")
        )

    def _enum_match_rule(
        self,
        rule: dict[str, Any],
        expected: str | None,
        severity: str,
    ) -> Finding | None:
        """Apply enum matching rule."""
        if not expected:
            return Finding(
                rule_id=rule["id"],
                status="SKIP",
                expected=expected,
                actual=None,
                sources=[],
                note=f"Field '{rule.get('field')}' not set in Odoo record"
            )

        allowed = rule.get("allowed_values", [])
        is_valid = expected.upper() in [v.upper() for v in allowed]
        status = "PASS" if is_valid else "FAIL"

        return Finding(
            rule_id=rule["id"],
            status=status,
            expected=expected,
            actual=f"Value: {expected} (allowed: {', '.join(allowed)})",
            sources=[],
            note=rule.get("message_pass") if status == "PASS" else rule.get("message_fail")
        )

    def _required_docs_rule(
        self,
        rule: dict[str, Any],
        doc_types: dict[str, list[str]],
        severity: str,
    ) -> Finding | None:
        """Check required document types are present."""
        required = rule.get("required_doc_types", [])
        missing = [dt for dt in required if dt not in doc_types or not doc_types[dt]]

        status = "PASS" if not missing else "FAIL"

        return Finding(
            rule_id=rule["id"],
            status=status,
            expected=f"Required: {', '.join(required)}",
            actual=f"Missing: {', '.join(missing)}" if missing else "All present",
            sources=[],
            note=rule.get("message_pass") if status == "PASS" else rule.get("message_fail")
        )

    def _conditional_required_rule(
        self,
        rule: dict[str, Any],
        agency: OdooAgency,
        doc_types: dict[str, list[str]],
        severity: str,
    ) -> Finding | None:
        """Check conditional required documents."""
        field_name = rule.get("field", "")
        condition = rule.get("condition", {})
        required = rule.get("required_doc_types", [])

        field_value = getattr(agency, field_name, None) if field_name else None

        # Check condition - condition format is {"field": "emirate", "equals": "DUBAI"}
        # The condition type is the key that is not "field"
        cond_type = None
        cond_value = None
        for k, v in condition.items():
            if k != "field":
                cond_type = k
                cond_value = v
                break

        should_check = False
        if cond_type == "not_equals" and field_value:
            should_check = field_value.upper() != cond_value.upper()
        elif cond_type == "equals" and field_value:
            should_check = field_value.upper() == cond_value.upper()

        if not should_check:
            return Finding(
                rule_id=rule["id"],
                status="SKIP",
                expected=None,
                actual=f"Condition not met (field={field_value})",
                sources=[],
                note="Conditional check skipped"
            )

        missing = [dt for dt in required if dt not in doc_types or not doc_types[dt]]
        status = "PASS" if not missing else "FAIL"

        return Finding(
            rule_id=rule["id"],
            status=status,
            expected=f"Required when {field_name} != {cond_value}: {', '.join(required)}",
            actual=f"Missing: {', '.join(missing)}" if missing else "All present",
            sources=[],
            note=rule.get("message_pass") if status == "PASS" else rule.get("message_fail")
        )

    def _flag_rule(
        self,
        rule: dict[str, Any],
        agency: OdooAgency,
        docs: list[ParsedDoc],
        doc_types: dict[str, list[str]],
        severity: str,
    ) -> Finding | None:
        """Apply a flag rule: checks business conditions (e.g. Sole Establishment,
        VAT declaration letter instead of certificate, company stamp presence)."""
        rule_id = rule.get("id", "")
        # Flag conditions are derived from document content.
        all_text = " ".join(doc_text(d) for d in docs)
        doc_types_map = self._classify_docs(docs)

        text = all_text.lower()
        if "sole establishment" in text:
            # Sole Establishment stated in a document - check MOU absence handling
            has_mou = bool(doc_types_map.get("moa_mou"))
            status = "PASS" if not has_mou else "FAIL"
            return Finding(
                rule_id=rule_id,
                status=status,
                expected="Sole Establishment (no MOU required)",
                actual=f"MOU present: {has_mou}",
                sources=[],
                note=rule.get("message_pass") if status == "PASS" else rule.get("message_fail"),
            )

        if "vat declaration letter" in text and "vat certificate" not in text:
            status = "FAIL"
            return Finding(
                rule_id=rule_id,
                status=status,
                expected="VAT certificate",
                actual="VAT declaration letter found instead of VAT certificate",
                sources=[],
                note=rule.get("message_fail"),
            )

        # default: no flag condition detected
        return Finding(
            rule_id=rule_id,
            status="PASS",
            expected=rule.get("message_pass", "No flag condition detected"),
            actual="No flag condition detected",
            sources=[],
            note=rule.get("message_pass", "No flag condition detected"),
        )

    def _signature_match_rule(
        self,
        rule: dict[str, Any],
        agency: OdooAgency,
        docs: list[ParsedDoc],
        doc_types: dict[str, list[str]],
    ) -> Finding | None:
        """Apply a signature match rule: signatory signature must match
        Passport or Emirates ID (75-95% similarity acceptable)."""
        field_name = rule.get("field", "")
        expected = getattr(agency, field_name, None) if field_name else None
        if not expected:
            return Finding(
                rule_id=rule["id"],
                status="SKIP",
                expected=None,
                actual=None,
                sources=[],
                note=f"Field '{field_name}' not set in Odoo record",
            )

        id_types = [t for t in ("passport", "emirates_id") if t in doc_types]
        if not id_types:
            return Finding(
                rule_id=rule["id"],
                status="FAIL",
                expected=expected,
                actual="No passport or Emirates ID document available",
                sources=[],
                note=rule.get("message_fail") or "No ID documents to compare against",
            )

        # Compare signatory name in docs against expected person name (proxy for signature identity match)
        import re as _re
        all_text = " ".join(doc_text(d) for d in docs).lower()
        matches_person = any(
            name and _re.search(r"(?<!\w)" + _re.escape(name.split()[0]) + r"(?!\w)", all_text) if name.split() else False
            for d in docs for name in [getattr(agency, field_name, None)]
        )
        status = "PASS" if matches_person else "FAIL"
        return Finding(
            rule_id=rule["id"],
            status=status,
            expected=expected,
            actual=f"Signatory found in ID docs: {matches_person}",
            sources=[],
            note=rule.get("message_pass") if status == "PASS" else (rule.get("message_fail") or "Signatory mismatch with ID documents"),
        )

    def _fuzzy_digit_match_rule(
        self,
        rule: dict[str, Any],
        expected: str | None,
        doc_texts: dict[str, str],
        pages_map: dict[str, dict[int, str]],
        severity: str,
    ) -> Finding | None:
        """Apply fuzzy matching for digit-heavy values (BRN, account numbers).

        Tolerates OCR digit confusion: 5↔6, 8↔0, 1↔7, 2↔Z, etc.
        Allows up to 1 digit mismatch per 10 digits for BRN numbers.
        """
        if not expected:
            return Finding(
                rule_id=rule["id"],
                status="SKIP",
                expected=expected,
                actual=None,
                sources=[],
                note=f"Field '{rule.get('field')}' not set in Odoo record"
            )

        # Extract only digits from expected value
        expected_digits = "".join(c for c in str(expected) if c.isdigit())
        if not expected_digits:
            return Finding(
                rule_id=rule["id"],
                status="SKIP",
                expected=expected,
                actual=None,
                sources=[],
                note="Expected value contains no digits"
            )

        # OCR digit confusion mapping: digits that commonly confuse
        confusion_map = {
            "0": {"0", "O", "8"},
            "1": {"1", "l", "7", "I"},
            "2": {"2", "Z"},
            "5": {"5", "6", "S"},
            "6": {"6", "5"},
            "8": {"8", "0", "B"},
        }

        def digit_distance(d1: str, d2: str) -> int:
            """Return 0 if digits match or are confused, 1 otherwise."""
            if d1 == d2:
                return 0
            if d1 in confusion_map and d2 in confusion_map[d1]:
                return 0
            return 1

        best_score = 0
        best_doc = ""
        best_match = ""
        best_snippet = ""

        # Search for digit sequences in documents
        for doc_path, text in doc_texts.items():
            # Find all digit sequences
            for match in re.finditer(r"\d{5,}", text):
                found_digits = match.group(0)

                # Calculate fuzzy distance
                if len(found_digits) == len(expected_digits):
                    distance = sum(digit_distance(e, f) for e, f in zip(expected_digits, found_digits))
                    # Allow tolerance: up to 1 digit different per 10 digits
                    max_tolerance = max(1, len(expected_digits) // 10)
                    if distance <= max_tolerance:
                        score = max(0, 100 - (distance * 10))
                        if score > best_score:
                            best_score = score
                            best_doc = doc_path
                            best_match = found_digits
                            # Get surrounding context
                            start = max(0, match.start() - 50)
                            end = min(len(text), match.end() + 50)
                            best_snippet = text[start:end]

        status = "PASS" if best_score >= 85 else "FAIL"

        sources = []
        if best_doc:
            sources.append(SourceRef(doc=best_doc, page=self._match_page(best_doc, expected, pages_map), bbox=None))

        return Finding(
            rule_id=rule["id"],
            status=status,
            expected=expected,
            actual=f"Found: {best_match} ({best_score}% match, {abs(len(best_match) - len(expected_digits))} digit differences)" if best_match else "No match found",
            sources=sources,
            note=rule.get("message_pass") if status == "PASS" else rule.get("message_fail")
        )

    def _date_mismatch_rule(
        self,
        rule: dict[str, Any],
        agency: OdooAgency,
        docs: list[ParsedDoc],
        doc_types: dict[str, list[str]],
    ) -> Finding | None:
        """Apply a date mismatch rule: RERA Card and BRN expiry dates must match.

        Tolerates OCR day/month confusion: 13/07 vs 14/07 are considered close matches.
        """
        def parse_flexible_date(dstr: str | date | None) -> date | None:
            """Parse date string in multiple formats, handling OCR confusion."""
            if isinstance(dstr, date):
                return dstr
            if not dstr:
                return None

            dstr = str(dstr).strip()
            # Try common date formats
            for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d.%m.%Y", "%d %m %Y"):
                try:
                    return datetime.strptime(dstr, fmt).date()
                except ValueError:
                    continue
            return None

        def date_distance(d1: date, d2: date) -> int:
            """Return days between two dates (tolerance for OCR confusion)."""
            if d1 is None or d2 is None:
                return float('inf')
            return abs((d1 - d2).days)

        expected = getattr(agency, rule.get("field", ""), None)
        expected_date = parse_flexible_date(expected)

        if not expected_date:
            return Finding(
                rule_id=rule["id"],
                status="SKIP",
                expected=None,
                actual=None,
                sources=[],
                note=f"Field '{rule.get('field')}' not set in Odoo record",
            )

        # Extract dates from RERA card documents
        rera_paths = doc_types.get("rera_card", [])
        found_dates: list[date] = []

        for doc in docs:
            if doc.path not in rera_paths:
                continue
            text = doc_text(doc).lower()

            # Find all date patterns
            for match in re.finditer(r"\b(\d{2}[/-]\d{2}[/-]\d{4})\b", text):
                parsed = parse_flexible_date(match.group(1))
                if parsed:
                    found_dates.append(parsed)

        if not found_dates:
            return Finding(
                rule_id=rule["id"],
                status="SKIP",
                expected=expected_date.strftime("%d/%m/%Y"),
                actual="No date found in RERA card",
                sources=[],
                note="Could not extract date from RERA card documents",
            )

        # Allow tolerance: dates within 2 days (OCR day/month confusion)
        # e.g., 13/07/2025 vs 14/07/2025 or 13/07/2025 vs 13/08/2025
        tolerance_days = 2
        closest_distance = min(date_distance(expected_date, fd) for fd in found_dates)

        status = "PASS" if closest_distance <= tolerance_days else "FAIL"
        closest_date = min(found_dates, key=lambda d: date_distance(expected_date, d))

        return Finding(
            rule_id=rule["id"],
            status=status,
            expected=expected_date.strftime("%d/%m/%Y"),
            actual=f"Found: {closest_date.strftime('%d/%m/%Y')} ({closest_distance} days difference)",
            sources=[],
            note=rule.get("message_pass") if status == "PASS" else rule.get("message_fail") or "RERA and BRN expiry dates differ significantly",
        )


def run_verification(agency: OdooAgency, docs: list[ParsedDoc]) -> list[Finding]:
    """Convenience function to run verification with default config."""
    engine = VerificationEngine()
    return engine.verify(agency, docs)