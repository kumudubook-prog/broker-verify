#!/usr/bin/env python3
"""Debug screenshot extraction to identify why fields aren't being extracted.

This script analyzes OCR text from screenshots and shows:
1. Raw OCR text
2. Which extraction patterns match
3. Which patterns fail and why
"""

import sys
import re
import json
from pathlib import Path
from bv.parse.docling_parser import parse_pdf
from bv.core.text import doc_text, flat_text
from bv.core.classify import classify_doc

def analyze_screenshot(image_path: str):
    """Analyze extraction patterns on a single screenshot."""
    print(f"\n{'='*80}")
    print(f"Analyzing: {Path(image_path).name}")
    print(f"{'='*80}\n")

    # Parse the image
    try:
        parsed = parse_pdf(image_path)
    except Exception as e:
        print(f"❌ Parse error: {e}")
        return

    # Get text
    text = doc_text(parsed)
    flat = flat_text(text)
    doc_types = classify_doc(parsed)

    print(f"Document classification: {doc_types}")
    print(f"\nRaw OCR text length: {len(text)} chars")
    print(f"Flattened text length: {len(flat)} chars\n")

    print("RAW OCR TEXT:")
    print("-" * 80)
    print(text[:2000])
    if len(text) > 2000:
        print(f"... ({len(text) - 2000} more chars)")
    print("-" * 80)

    # Test extraction patterns
    patterns = {
        "full_name/company": [
            r"(?:COMPANY NAME|BUSINESS NAME|LEGAL NAME[^:]*)[: ]{1,3}([A-Z][A-Z0-9&.,'\- ]{5,80}?)(?=\s+(?:TRADE|LICENSE|EXPIRY|CITY|COUNTRY|RERA|REGISTRATION)\b)",
        ],
        "trade_license": [
            r"(?:TRADE\s+)?LICEN[sc]E\s*(?:NO\.?|NUMBER)\s*[:#]?\s*(?:\S+\s+){0,8}?(\d{6,10})\b",
            r"\b(\d{7})\b",
        ],
        "vat": [
            r"\b(\d{15})\b",
        ],
        "rera_no": [
            r"RERA\s*(?:NO\.?|NUMBER|CERTIFICATION NO\.?)\s*[:#]?\s*(?:\S+\s+){0,4}?(\d{4,12})\b",
        ],
        "brn_no": [
            r"BRN\s*(?:NO\.?|NUMBER)?\s*[:#]?\s*(?:\S+\s+){0,4}?(\d{4,10})\b",
            r"CARD\s*(?:NO\.?|NUMBER)\s*[:#]?\s*(?:\S+\s+){0,4}?(\d{4,10})\b",
        ],
        "bank_name": [
            r"\b([A-Z][A-Za-z]{1,}(?:\s+[A-Z][A-Za-z]*){0,5}\s+(?:Bank|BANK|PJSC))\b",
        ],
        "bank_account_no": [
            r"(?:BANK ACCOUNT NO\.?|ACCOUNT NO\.?|ACCOUNT NUMBER|A/C NO\.?)\s*[:#]?\s*(?:\S+\s+){0,8}?(\d{6,18})\b",
            r"ACCOUNT (?:WITH IBAN )?(?:US )?NUMBER\s+(\d{6,18})\b",
        ],
        "bank_branch": [
            r"\b([A-Z][A-Za-z]*(?:\s+[A-Z][A-Za-z]*){0,5}\s+BRANCH)\b",
        ],
        "swift": [
            r"\b([A-Z]{4}AE[A-Z0-9]{2,6})\b",
        ],
        "iban": [
            r"\b(AE\s?\d{20,24})\b",
        ],
        "emirate": [
            r"\b(DUBAI|SHARJAH|AJMAN|FUJAIRAH|RAS[ _-]?AL[ _-]?KHAIMAH|UMM[ _-]?AL[ _-]?QUWAIN)\b",
            r"\b(ABU[ _-]?DHABI)\b(?!\s+ISLAMIC\s+BANK)",
        ],
        "address": [
            r"ADDRESS[: ]*([A-Za-z0-9\s,.\-]+?)(?=\n\n|\b(?:PHONE|EMAIL|CITY|COUNTRY)\b)",
        ],
        "position": [
            r"(?:DESIGNATION|TITLE|POSITION)\b(?:\s+\S+){0,10}?\s\b(OWNER|MANAGER|PARTNER|DIRECTOR)\b",
            r"\b(OWNER|MANAGER|PARTNER|DIRECTOR|SALES MANAGER)\b",
        ],
    }

    print("\n\nEXTRACTION PATTERN TEST:")
    print("-" * 80)

    for field, field_patterns in patterns.items():
        print(f"\n📋 Field: {field}")
        matched = False
        for i, pattern in enumerate(field_patterns, 1):
            try:
                matches = list(re.finditer(pattern, flat, re.IGNORECASE))
                if matches:
                    print(f"  ✓ Pattern {i} matched ({len(matches)} result(s))")
                    for j, match in enumerate(matches[:3], 1):
                        value = match.group(1).strip() if match.groups() else match.group(0).strip()
                        snippet = value[:60] + "..." if len(value) > 60 else value
                        print(f"    [{j}] {snippet}")
                    matched = True
                else:
                    print(f"  ✗ Pattern {i}: No match")
                    # Show the pattern for debugging
                    print(f"      Pattern: {pattern[:70]}...")
            except Exception as e:
                print(f"  ✗ Pattern {i}: Error - {e}")

        if not matched:
            print(f"  ⚠️  No patterns matched for {field}")

    print("\n" + "="*80)

def main():
    data_dir = Path("/home/orion/Downloads/N CAPITAL Real Estate")

    if not data_dir.exists():
        print(f"❌ Data directory not found: {data_dir}")
        sys.exit(1)

    # Find all screenshot files
    screenshots = list(data_dir.rglob("*.png")) + list(data_dir.rglob("*.jpg"))

    if not screenshots:
        print(f"❌ No screenshots found in {data_dir}")
        sys.exit(1)

    print(f"Found {len(screenshots)} screenshot(s)")

    for screenshot in screenshots[:3]:  # Analyze first 3
        analyze_screenshot(str(screenshot))

if __name__ == "__main__":
    main()
