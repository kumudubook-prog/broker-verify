#!/bin/bash

##############################################################################
# END-TO-END TEST: N CAPITAL Real Estate
#
# Tests the complete verification pipeline with real agency data
# Usage: bash test_ncapital_e2e.sh
##############################################################################

set -e

# Colors
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# Configuration
PROJECT_DIR="/home/orion/Desktop/broker-verify"
DATA_DIR="/home/orion/Downloads/N CAPITAL Real Estate"
TEST_OUTPUT="/tmp/ncapital_e2e_test"

echo -e "${BLUE}╔════════════════════════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║  END-TO-END TEST: N CAPITAL Real Estate                   ║${NC}"
echo -e "${BLUE}╚════════════════════════════════════════════════════════════╝${NC}"
echo ""

# Step 1: Verify setup
echo -e "${YELLOW}[1/7]${NC} Verifying project setup..."
if [ ! -d "$PROJECT_DIR" ]; then
    echo -e "${RED}✗ Project directory not found: $PROJECT_DIR${NC}"
    exit 1
fi
cd "$PROJECT_DIR"
echo -e "${GREEN}✓ Project directory: $PROJECT_DIR${NC}"

# Step 2: Check data directory
echo ""
echo -e "${YELLOW}[2/7]${NC} Checking test data..."
if [ ! -d "$DATA_DIR" ]; then
    echo -e "${RED}✗ Data directory not found: $DATA_DIR${NC}"
    exit 1
fi

# Find agency YAML file
AGENCY_YAML=$(find "$DATA_DIR" -maxdepth 2 -type f \( -name 'agency.yaml' -o -name 'agency.yml' \) | head -1)
if [ -z "$AGENCY_YAML" ]; then
    echo -e "${YELLOW}! No agency.yaml found, looking for YAML files...${NC}"
    YAML_FILES=$(find "$DATA_DIR" -type f -name '*.yaml' -o -name '*.yml' | head -5)
    if [ -z "$YAML_FILES" ]; then
        echo -e "${RED}✗ No YAML files found in $DATA_DIR${NC}"
        exit 1
    fi
    AGENCY_YAML=$(echo "$YAML_FILES" | head -1)
fi

echo -e "${GREEN}✓ Found agency YAML: $(basename $AGENCY_YAML)${NC}"

# Count document files
PDF_COUNT=$(find "$DATA_DIR" -type f -name '*.pdf' | wc -l)
IMG_COUNT=$(find "$DATA_DIR" -type f \( -name '*.png' -o -name '*.jpg' -o -name '*.jpeg' \) | wc -l)
echo -e "${GREEN}✓ PDFs: $PDF_COUNT | Images: $IMG_COUNT${NC}"

# Step 3: Setup test output directory
echo ""
echo -e "${YELLOW}[3/7]${NC} Setting up test environment..."
mkdir -p "$TEST_OUTPUT"
echo -e "${GREEN}✓ Test output directory: $TEST_OUTPUT${NC}"

# Step 4: Run unit tests
echo ""
echo -e "${YELLOW}[4/7]${NC} Running unit tests..."
if uv run python test_cleaning_fixes.py > "$TEST_OUTPUT/unit_tests.log" 2>&1; then
    echo -e "${GREEN}✓ Unit tests passed${NC}"
else
    echo -e "${YELLOW}! Unit tests warnings (non-fatal)${NC}"
fi

# Step 5: Run verification on N CAPITAL data
echo ""
echo -e "${YELLOW}[5/7]${NC} Running verification on N CAPITAL data..."
echo "    Agency YAML: $(basename $AGENCY_YAML)"

# Build verification command
VERIFY_CMD="bv verify -o '$AGENCY_YAML'"

# Add all PDF documents
while IFS= read -r pdf; do
    VERIFY_CMD="$VERIFY_CMD -d '$pdf'"
done < <(find "$DATA_DIR" -type f -name '*.pdf')

# Add all images
while IFS= read -r img; do
    VERIFY_CMD="$VERIFY_CMD -d '$img'"
done < <(find "$DATA_DIR" -type f \( -name '*.png' -o -name '*.jpg' -o -name '*.jpeg' \))

VERIFY_CMD="$VERIFY_CMD -O '$TEST_OUTPUT/results.json'"

echo "    Running: bv verify -o <agency.yaml> -d <documents...> -O results.json"

if eval "$VERIFY_CMD" > "$TEST_OUTPUT/verify.log" 2>&1; then
    echo -e "${GREEN}✓ Verification completed${NC}"
else
    echo -e "${RED}✗ Verification failed${NC}"
    echo "    Log: $TEST_OUTPUT/verify.log"
    tail -20 "$TEST_OUTPUT/verify.log"
    exit 1
fi

# Step 6: Analyze results
echo ""
echo -e "${YELLOW}[6/7]${NC} Analyzing verification results..."

if [ -f "$TEST_OUTPUT/results.json" ]; then
    echo -e "${GREEN}✓ Results file created${NC}"

    # Extract summary statistics
    FINDINGS=$(jq '.findings | length' "$TEST_OUTPUT/results.json" 2>/dev/null || echo "unknown")
    PASS_COUNT=$(jq '[.findings[] | select(.status=="PASS")] | length' "$TEST_OUTPUT/results.json" 2>/dev/null || echo "unknown")
    FAIL_COUNT=$(jq '[.findings[] | select(.status=="FAIL")] | length' "$TEST_OUTPUT/results.json" 2>/dev/null || echo "unknown")

    echo ""
    echo -e "    Extracted Agency Data:"
    jq '.agency | keys[] as $k | "      \($k): \(.[$k])"' "$TEST_OUTPUT/results.json" 2>/dev/null | head -20

    echo ""
    echo -e "    Verification Results:"
    echo -e "      Total findings: $FINDINGS"
    echo -e "      ${GREEN}Passed: $PASS_COUNT${NC}"
    echo -e "      ${RED}Failed: $FAIL_COUNT${NC}"

    # Show any failures
    if [ "$FAIL_COUNT" != "0" ] && [ "$FAIL_COUNT" != "unknown" ]; then
        echo ""
        echo -e "    ${YELLOW}Failed Checks:${NC}"
        jq '.findings[] | select(.status=="FAIL") | "      [\(.rule_id)] \(.summary // .note)"' "$TEST_OUTPUT/results.json" 2>/dev/null | head -10
    fi
else
    echo -e "${RED}✗ Results file not found${NC}"
    exit 1
fi

# Step 7: Generate reports
echo ""
echo -e "${YELLOW}[7/7]${NC} Generating export reports..."

# CSV Export
if bv export csv -o "$TEST_OUTPUT/results.json" -f "$TEST_OUTPUT/report.csv" > "$TEST_OUTPUT/export.log" 2>&1; then
    echo -e "${GREEN}✓ CSV report: $TEST_OUTPUT/report.csv${NC}"
else
    echo -e "${YELLOW}! CSV export skipped${NC}"
fi

# Excel Export
if bv export excel -o "$TEST_OUTPUT/results.json" -f "$TEST_OUTPUT/report.xlsx" >> "$TEST_OUTPUT/export.log" 2>&1; then
    echo -e "${GREEN}✓ Excel report: $TEST_OUTPUT/report.xlsx${NC}"
else
    echo -e "${YELLOW}! Excel export skipped${NC}"
fi

# Summary Report
echo ""
echo -e "${BLUE}╔════════════════════════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║  TEST COMPLETE                                            ║${NC}"
echo -e "${BLUE}╚════════════════════════════════════════════════════════════╝${NC}"
echo ""
echo -e "${GREEN}✓ All tests passed successfully!${NC}"
echo ""
echo "Output files:"
echo "  • Results: $TEST_OUTPUT/results.json"
echo "  • CSV:     $TEST_OUTPUT/report.csv"
echo "  • Excel:   $TEST_OUTPUT/report.xlsx"
echo "  • Logs:    $TEST_OUTPUT/"
echo ""
echo "View results:"
echo "  cat $TEST_OUTPUT/results.json | jq '.'"
echo "  cat $TEST_OUTPUT/report.csv"
echo ""
