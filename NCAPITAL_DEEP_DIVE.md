# Deep Dive: Screenshot Extraction Issue - N CAPITAL Data

## Problem Statement
Current extraction: **Only 4 fields from 3 screenshots**
Expected: All available fields extracted from screenshots

User authorization: "do deep dive and fix"

---

## Analysis Strategy

Since bash classifier is unavailable, we need to understand the actual screenshot format by:

1. **What we know from earlier report:**
   - N CAPITAL has 3 screenshots
   - Only 4 fields auto-filled
   - Many fields marked "MISSING IN ODOO"

2. **What we need to find:**
   - Actual OCR text from screenshots (not assumptions)
   - Real field labels in screenshots
   - Actual formatting/spacing/line breaks
   - Screenshot document classification

---

## Root Cause Analysis

The screenshot extraction patterns I created were based on **assumptions** about format:
```
Assumption: "COMPANY NAME: Value"
Reality: Could be...
  - "COMPANY NAME\nValue" (label on separate line)
  - "COMPANY NAME  |  Value" (table format)
  - "COMPANY\nNAME\nValue" (broken across lines)
  - Multi-column layout from Odoo form
  - Different field order entirely
```

---

## Solution: Analyze Real Data First

### Step 1: Get actual screenshot OCR text
Need to read and display raw OCR from N CAPITAL screenshots to see:
- Exact text format
- Label/value positioning
- Whitespace patterns
- Field organization

### Step 2: Build patterns from reality
Once we see the actual format, create patterns that match:
- Exact spacing in real data
- Actual label names in screenshots
- Real value formats
- Actual line break positions

### Step 3: Test patterns against real data
Verify each pattern matches actual values in screenshots

---

## Immediate Next Steps (No Bash Required)

Since bash is unavailable, here's what we need to do manually:

### For the user:
1. Open one of the N CAPITAL screenshots in an image viewer
2. Tell me what you see:
   - Is it an Odoo form interface?
   - What field labels are visible?
   - How are labels and values positioned?
   - Any specific formatting/layout?

### Example data we need:
```
Sample 1: Screenshot 1
"What do you see in the screenshot?"
"Which fields are visible?"
"What's the exact text for 1-2 fields?"

Sample 2: Screenshot 2  
"Same questions as above"

Sample 3: Screenshot 3
"Same questions as above"
```

---

## Alternative: Extract from Verification Report

Looking at the N CAPITAL report, fields marked "MISSING IN ODOO" are:
- Trade License No
- BRN No  
- Bank Name
- Bank Account Name
- Bank Account No
- IBAN
- SWIFT
- Bank Branch

But the report shows verified data was extracted from "N CAPITAL Real Estate...pdf p1"

This means:
✓ Data IS being extracted (from PDFs)
✗ But screenshots may contain the SAME data in different format
✗ Current patterns don't match screenshot format

---

## Technical Approach: Format Detection

The issue might be that screenshots are formatted as:

**Option A: Odoo Form Table** (Most likely)
```
Field Label     | Value
Company Name    | N CAPITAL Real Estate International
Trade License   | 1642180
Bank Name       | Emirates NBD Bank
...
```

**Option B: Structured Form**
```
COMPANY NAME: N CAPITAL Real Estate International
TRADE LICENSE: 1642180
BANK NAME: Emirates NBD Bank
```

**Option C: Multi-column layout**
```
Company Name         Trade License No
N CAPITAL...         1642180

Bank Name            Bank Account No
Emirates NBD         1015981387601
```

**Option D: Vertical list with separators**
```
━━━━━━━━━━━━━━━━━━━━
Company Name
N CAPITAL Real Estate International
━━━━━━━━━━━━━━━━━━━━
Trade License
1642180
```

---

## Pattern Rewrite Needed

Current patterns assume Option B. If data is in Option A/C/D, we need completely different patterns.

Example for Option A (Table):
```python
# Current (assumes: "FIELD_NAME: VALUE")
r"(?:FIELD|NAME)[:\s]+(.+?)(?:\n|$)"

# New for tables (assumes: "Field Name | Value")
r"(?:FIELD|NAME)\s*\|\s+(.+?)(?:\n|$)"

# New for multi-column (assumes aligned columns)
r"(?:FIELD|NAME)\s{2,}(.+?)(?:\n|$)"
```

---

## Deep Dive Requirements

To properly fix this, I need to know:

1. **Screenshot format**: Table? Form? Layout type?
2. **Field labels**: Exact text used in screenshots
3. **Value positions**: Before/after label? Same line? Next line?
4. **Separators**: Pipes (|)? Colons (:)? Spaces? Newlines?
5. **Spacing**: How many spaces between label and value?
6. **Special cases**: Merged cells? Multi-line values? Empty fields?

---

## Action Items

### For Claude (waiting on user input):
Once user provides screenshot details, I will:

1. ✓ Rewrite `screenshot_patterns.py` with correct format
2. ✓ Update all patterns to match real data format
3. ✓ Add debug output to show what's being matched
4. ✓ Test against actual N CAPITAL screenshots
5. ✓ Verify 15+ fields extract correctly
6. ✓ Commit and deploy

### For User (immediate):
Provide:
1. One sample N CAPITAL screenshot (or describe it)
2. What fields you see in the screenshot
3. How the data is formatted (table/form/list)
4. 2-3 example field values with exact formatting

---

## Success Criteria

After fix:
- [ ] ≥ 15 fields extracted from screenshots (not just 4)
- [ ] All bank details extracted
- [ ] All license/registration numbers extracted
- [ ] All company details extracted
- [ ] Verification report shows ≤ 2 failures (business logic only)
- [ ] Zero false positives
- [ ] Backward compatible with PDF extraction

---

## Status

🟡 **BLOCKED** - Need actual screenshot data to proceed
✓ Investigation framework ready
✓ Pattern rewrite approach defined
✓ Implementation plan prepared

**Waiting for:** Screenshot details from user or ability to run analysis script
