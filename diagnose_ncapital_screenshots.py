#!/usr/bin/env python3
"""Diagnose why only 4 fields extract from N CAPITAL screenshots."""

import json
from pathlib import Path
from bv.parse.docling_parser import parse_pdf
from bv.core.text import doc_text, flat_text
from bv.core.classify import classify_doc
from bv.extract.screenshot_patterns import extract_field_from_screenshot, SCREENSHOT_PATTERNS

def diagnose_screenshot(filepath):
    """Analyze a screenshot to see what fields are available."""

    print(f"\n{'='*80}")
    print(f"ANALYZING: {Path(filepath).name}")
    print('='*80)

    try:
        parsed = parse_pdf(str(filepath))
        text = doc_text(parsed)
        flat = flat_text(text)
        doc_types = classify_doc(parsed)

        print(f"Classification: {doc_types}")
        print(f"Text length: {len(text)} chars")
        print(f"Flattened length: {len(flat)} chars")
        print(f"\n{'─'*80}")
        print("RAW OCR TEXT (first 2000 chars):")
        print('─'*80)
        print(text[:2000])
        if len(text) > 2000:
            print(f"\n... ({len(text) - 2000} more chars)")

        # Try to extract each field
        print(f"\n{'─'*80}")
        print("FIELD EXTRACTION ATTEMPTS:")
        print('─'*80)

        extracted_count = 0
        field_results = {}

        for field in sorted(SCREENSHOT_PATTERNS.keys()):
            value = extract_field_from_screenshot(field, text)
            if value:
                print(f"✓ {field:25s} = {value[:70]}")
                extracted_count += 1
                field_results[field] = value
            else:
                print(f"✗ {field:25s} = NOT FOUND")

        print(f"\n{'─'*80}")
        print(f"SUMMARY: Extracted {extracted_count} fields")
        print('─'*80)

        # Show which fields are potentially available but not matching
        print("\nFIELD AVAILABILITY ANALYSIS:")
        print("Looking for field indicators in text...\n")

        field_indicators = {
            "full_name": ["COMPANY NAME", "BUSINESS NAME", "LEGAL NAME"],
            "address": ["ADDRESS", "LOCATION", "OFFICE"],
            "trade_license": ["TRADE LICENSE", "LICENSE NO", "LIC NO"],
            "bank_name": ["BANK NAME", "BANK", "PJSC"],
            "bank_account_name": ["ACCOUNT NAME", "ACCOUNT HOLDER"],
            "bank_account_no": ["ACCOUNT NO", "ACCOUNT NUMBER", "A/C NO"],
            "iban": ["IBAN"],
            "swift": ["SWIFT", "SWIFT CODE", "BIC"],
        }

        text_upper = text.upper()
        for field, indicators in field_indicators.items():
            found_indicators = [ind for ind in indicators if ind in text_upper]
            if found_indicators:
                status = "✓ FOUND" if field in field_results else "⚠ AVAILABLE BUT NOT EXTRACTED"
                print(f"{field:25s} {status:40s} (indicators: {', '.join(found_indicators)})")

        return field_results

    except Exception as e:
        print(f"❌ Error parsing: {e}")
        import traceback
        traceback.print_exc()
        return {}

def main():
    base_dir = Path("/home/orion/Downloads/N CAPITAL Real Estate")

    # Look for the specific screenshots
    screenshots = [
        "screen_N CAPITAL Real Estate - Screenshot 1.png",
        "screen_N CAPITAL Real Estate - Screenshot 2.png",
        "screen_N CAPITAL Real Estate - Screenshot 3.png",
    ]

    all_results = {}

    for screenshot_name in screenshots:
        filepath = base_dir / screenshot_name
        if filepath.exists():
            results = diagnose_screenshot(str(filepath))
            all_results[screenshot_name] = results
        else:
            print(f"\n❌ File not found: {filepath}")

    # Summary
    print(f"\n\n{'='*80}")
    print("OVERALL SUMMARY")
    print('='*80)

    all_extracted_fields = set()
    for screenshot_name, results in all_results.items():
        print(f"\n{screenshot_name}:")
        print(f"  Extracted: {len(results)} fields")
        for field, value in results.items():
            print(f"    - {field}: {value[:50]}")
            all_extracted_fields.add(field)

    print(f"\nTotal unique fields extracted: {len(all_extracted_fields)}")
    print(f"Fields: {', '.join(sorted(all_extracted_fields))}")

if __name__ == "__main__":
    main()
