#!/usr/bin/env python3
"""Analyze the actual N CAPITAL data to understand what's being extracted."""

import json
from pathlib import Path
from bv.parse.docling_parser import parse_pdf
from bv.core.text import doc_text, flat_text
from bv.core.classify import classify_doc

def main():
    data_dir = Path("/home/orion/Downloads/N CAPITAL Real Estate")

    if not data_dir.exists():
        print(f"❌ Data directory not found: {data_dir}")
        return

    print("=" * 80)
    print("ANALYZING N CAPITAL REAL ESTATE DATA")
    print("=" * 80)

    # Find all files
    files = {
        "screenshots": list(data_dir.rglob("*.png")) + list(data_dir.rglob("*.jpg")),
        "pdfs": list(data_dir.rglob("*.pdf")),
        "yaml": list(data_dir.rglob("*.yaml")) + list(data_dir.rglob("*.yml")),
        "json": list(data_dir.rglob("*.json")),
    }

    for file_type, file_list in files.items():
        print(f"\n{file_type.upper()}: {len(file_list)} files")
        for f in sorted(file_list)[:5]:
            print(f"  - {f.name}")

    # Analyze each screenshot
    print("\n" + "=" * 80)
    print("SCREENSHOT ANALYSIS")
    print("=" * 80)

    for i, screenshot in enumerate(sorted(files["screenshots"])[:3], 1):
        print(f"\n[Screenshot {i}] {screenshot.name}")
        print("-" * 80)

        try:
            parsed = parse_pdf(str(screenshot))
            text = doc_text(parsed)
            doc_types = classify_doc(parsed)

            print(f"Classification: {doc_types}")
            print(f"Text length: {len(text)} chars")
            print(f"\nFirst 1500 chars of OCR text:")
            print(text[:1500])

            if len(text) > 1500:
                print(f"\n... ({len(text) - 1500} more chars)")

        except Exception as e:
            print(f"❌ Error parsing: {e}")

    # Check if agency.yaml exists
    print("\n" + "=" * 80)
    print("ODOO AGENCY DATA")
    print("=" * 80)

    if files["yaml"]:
        yaml_file = files["yaml"][0]
        print(f"\n Found: {yaml_file.name}")
        with open(yaml_file) as f:
            content = f.read()
            print(f"Content length: {len(content)} chars")
            print(f"\nFirst 1000 chars:")
            print(content[:1000])
    else:
        print("❌ No YAML agency file found")

    # List all files for reference
    print("\n" + "=" * 80)
    print("ALL FILES IN DIRECTORY")
    print("=" * 80)
    all_files = list(data_dir.rglob("*"))
    for f in sorted(all_files):
        if f.is_file():
            size_kb = f.stat().st_size / 1024
            print(f"{f.relative_to(data_dir)} ({size_kb:.1f} KB)")

if __name__ == "__main__":
    main()
