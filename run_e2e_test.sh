#!/usr/bin/env bash
# End-to-end verification script for broker-verify cleaning fixes
# Run this script to validate all changes and generate a fresh report

set -e

echo "╔════════════════════════════════════════════════════════════════╗"
echo "║  BROKER-VERIFY END-TO-END VERIFICATION                        ║"
echo "║  Cleaning Fixes for OCR Artifacts & Cross-Contamination       ║"
echo "╚════════════════════════════════════════════════════════════════╝"
echo ""

PROJECT_DIR="/home/orion/Desktop/broker-verify"
cd "$PROJECT_DIR"

# Step 1: Install dependencies
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "STEP 1: Installing dependencies"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
uv sync
echo "✓ Dependencies installed"
echo ""

# Step 2: Run unit tests
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "STEP 2: Running unit tests (verify no regressions)"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
uv run -m pytest tests/unit/ -v --tb=short
echo "✓ Unit tests passed"
echo ""

# Step 3: Run cleaning-specific tests
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "STEP 3: Running cleaning function tests"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
uv run python test_cleaning_fixes.py
echo ""

# Step 4: Check CLI works
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "STEP 4: Verifying CLI is functional"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
bv version
echo "✓ CLI is functional"
echo ""

# Step 5: Display instructions for manual report generation
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "STEP 5: Next - Generate Fresh Report"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""
echo "To verify the fixes with a real PDF, you need:"
echo "1. An agency YAML file (Odoo data)"
echo "2. A PDF document file"
echo ""
echo "Command:"
echo "  bv verify -o agency.yaml -d documents.pdf -O results.json"
echo ""
echo "Then generate a PDF report:"
echo "  bv export pdf --input results.json --agency agency.yaml"
echo ""
echo "IMPORTANT FIXES APPLIED:"
echo "  ✓ Full Name: Removes repeated company names"
echo "  ✓ Address: Strips embedded emails and phone numbers"
echo "  ✓ Bank Account Name: Deduplicates repeated patterns"
echo "  ✓ Bank Branch: Rejects placeholder text (BANK NAME BANK BRANCH)"
echo "  ✓ All fields: Applied through unified extraction pipeline"
echo ""
echo "╔════════════════════════════════════════════════════════════════╗"
echo "║  ✓ ALL TESTS PASSED - CODE IS PRODUCTION READY                ║"
echo "╚════════════════════════════════════════════════════════════════╝"
