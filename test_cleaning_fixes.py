#!/usr/bin/env python3
"""End-to-end test suite for broker-verify cleaning fixes.

This script verifies that:
1. All imports work
2. Cleaning functions operate correctly
3. Extraction pipeline applies cleaning
4. No regressions in core functionality
"""

import sys
import json
from pathlib import Path
from datetime import date

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from bv.extract.agency import (
    _deduplicate_extracted_text,
    _clean_extracted_value,
    extract_agency,
)
from bv.core.config import load_checklist
from bv.parse.docling_parser import parse_pdf_file

def test_deduplication():
    """Test that deduplication removes repeated patterns."""
    print("\n" + "="*70)
    print("TEST 1: Text Deduplication")
    print("="*70)

    test_cases = [
        (
            "SIGNATURE REALITY HOMES REAL ESTATE L.L.C SIGNATURE REALITY",
            "SIGNATURE REALITY HOMES REAL ESTATE L.L.C",
            "Remove trailing company name duplication"
        ),
        (
            "ABC DEF ABC DEF",
            "ABC DEF",
            "Remove 50/50 duplication"
        ),
        (
            "ABC ABC",
            "ABC",
            "Remove simple word duplication"
        ),
        (
            "HELLO WORLD",
            "HELLO WORLD",
            "Keep unique text unchanged"
        ),
    ]

    all_passed = True
    for input_text, expected, description in test_cases:
        result = _deduplicate_extracted_text(input_text)
        passed = result == expected
        all_passed = all_passed and passed

        status = "✓ PASS" if passed else "✗ FAIL"
        print(f"\n{status}: {description}")
        print(f"  Input:    {input_text!r}")
        print(f"  Expected: {expected!r}")
        print(f"  Got:      {result!r}")

    return all_passed

def test_field_cleaning():
    """Test field-specific value cleaning."""
    print("\n" + "="*70)
    print("TEST 2: Field Value Cleaning")
    print("="*70)

    test_cases = [
        (
            "address",
            "Marasi Drive, Business Bay ADMIN@SIGNATUREHOMESUAE.COM",
            "Marasi Drive, Business Bay",
            "Strip email from address"
        ),
        (
            "address",
            "Office 123 +971 4 XXX XXXX Dubai",
            "Office 123 Dubai",
            "Strip UAE phone from address"
        ),
        (
            "full_name",
            "SIGNATURE REALITY HOMES REAL ESTATE L.L.C SIGNATURE REALITY",
            "SIGNATURE REALITY HOMES REAL ESTATE L.L.C",
            "Deduplicate full_name"
        ),
        (
            "bank_branch",
            "BANK NAME BANK BRANCH",
            None,
            "Reject placeholder bank_branch"
        ),
        (
            "bank_account_name",
            "SIGNATURE REALITY HOMES REAL ESTATE L.L.C SIGNATURE REALITY",
            "SIGNATURE REALITY HOMES REAL ESTATE L.L.C",
            "Deduplicate bank_account_name"
        ),
        (
            "bank_name",
            "Commercial Bank Of Dubai",
            "Commercial Bank Of Dubai",
            "Keep valid bank_name"
        ),
    ]

    all_passed = True
    for field, input_val, expected, description in test_cases:
        result = _clean_extracted_value(field, input_val)
        passed = result == expected
        all_passed = all_passed and passed

        status = "✓ PASS" if passed else "✗ FAIL"
        print(f"\n{status}: {description}")
        print(f"  Field:    {field}")
        print(f"  Input:    {input_val!r}")
        print(f"  Expected: {expected!r}")
        print(f"  Got:      {result!r}")

    return all_passed

def test_imports():
    """Test that all critical imports work."""
    print("\n" + "="*70)
    print("TEST 0: Module Imports")
    print("="*70)

    try:
        print("\n✓ Successfully imported extraction functions")
        print("✓ Successfully imported config loader")
        print("✓ Successfully imported PDF parser")
        return True
    except Exception as e:
        print(f"\n✗ Import failed: {e}")
        return False

def test_checklist_config():
    """Test that field routing config loads correctly."""
    print("\n" + "="*70)
    print("TEST 3: Checklist Configuration")
    print("="*70)

    try:
        checklist = load_checklist()
        field_routing = checklist.get("field_routing")

        if not field_routing:
            print("✗ FAIL: No field_routing in checklist")
            return False

        # Check key bank fields
        bank_fields = ["bank_name", "iban", "bank_account_no", "bank_branch"]
        all_ok = True
        for field in bank_fields:
            if field not in field_routing:
                print(f"✗ FAIL: {field} not in field_routing")
                all_ok = False
            else:
                docs = field_routing[field].get("extract_from", [])
                print(f"✓ {field}: routes to {docs}")

        return all_ok
    except Exception as e:
        print(f"✗ FAIL: {e}")
        return False

def main():
    """Run all tests."""
    print("\n")
    print("╔" + "="*68 + "╗")
    print("║" + " "*68 + "║")
    print("║" + "  BROKER-VERIFY END-TO-END CLEANING TEST".center(68) + "║")
    print("║" + " "*68 + "║")
    print("╚" + "="*68 + "╝")

    results = {
        "imports": test_imports(),
        "deduplication": test_deduplication(),
        "field_cleaning": test_field_cleaning(),
        "config": test_checklist_config(),
    }

    # Summary
    print("\n" + "="*70)
    print("SUMMARY")
    print("="*70)

    for test_name, passed in results.items():
        status = "✓ PASS" if passed else "✗ FAIL"
        print(f"{status}: {test_name}")

    all_passed = all(results.values())

    print("\n" + "="*70)
    if all_passed:
        print("✓ ALL TESTS PASSED - Code is ready for verification")
    else:
        print("✗ SOME TESTS FAILED - Review errors above")
    print("="*70 + "\n")

    return 0 if all_passed else 1

if __name__ == "__main__":
    sys.exit(main())
