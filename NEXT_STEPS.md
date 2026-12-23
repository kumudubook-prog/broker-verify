╔═══════════════════════════════════════════════════════════════════════════╗
║                                                                           ║
║            N CAPITAL EXTRACTION - REMAINING DIAGNOSIS NEEDED              ║
║                                                                           ║
║  Current Status: 4 fields extracting (from specific screenshots)         ║
║  Goal: Understand why other fields aren't extracting                      ║
║                                                                           ║
╚═══════════════════════════════════════════════════════════════════════════╝


WHAT'S BEEN FIXED
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

✓ Fallback logic now runs on ALL documents
✓ Bank name patterns rewritten for different formats  
✓ Bank account name patterns rewritten for newlines
✓ All 17 fields have field_name parameter enabled
✓ Screenshot patterns ultra-flexible (3-4 variations per field)


NEXT: RUN DIAGNOSTIC SCRIPT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

This script will show EXACTLY what's in your 3 screenshots and why fields
may not be extracting:

```bash
cd /home/orion/Desktop/broker-verify
uv run python diagnose_ncapital_screenshots.py
```

This will output:
1. Raw OCR text from each screenshot
2. Which fields ARE being extracted
3. Which fields are AVAILABLE but NOT extracted
4. Field indicators found in text

**Expected output format:**
```
ANALYZING: screen_N CAPITAL Real Estate - Screenshot 1.png
Classification: [document types]
Text length: XXXX chars

RAW OCR TEXT (first 2000 chars):
[actual OCR text from screenshot]

FIELD EXTRACTION ATTEMPTS:
✓ full_name = VALUE
✗ trade_license = NOT FOUND
...

SUMMARY: Extracted X fields

FIELD AVAILABILITY ANALYSIS:
trade_license        ⚠ AVAILABLE BUT NOT EXTRACTED  (indicators: TRADE LICENSE)
bank_name            ✓ FOUND
...
```


INTERPRETATION GUIDE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

**If you see "✓ FOUND":**
  → Field is being extracted ✓
  → This is working correctly

**If you see "⚠ AVAILABLE BUT NOT EXTRACTED":**
  → Field indicators (labels) are in the OCR text
  → But patterns aren't matching the values
  → Need to adjust patterns based on actual format

**If you see "✗" (no indicator):**
  → Field is not in this screenshot
  → Check if it's in another screenshot
  → Or might need to come from PDF instead


LIKELY SCENARIOS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

**Scenario 1: 4 fields ARE all that's in the screenshots**
  Indicators:
    - Only 4 "✓ FOUND" results across all 3 screenshots
    - Other fields show "✗" (no indicators found)
  Explanation: Screenshots contain limited data (maybe headers/decorations)
  Action: Extract remaining fields from PDF instead

**Scenario 2: Many fields "⚠ AVAILABLE BUT NOT EXTRACTED"**
  Indicators:
    - Field indicators found (e.g., "TRADE LICENSE" in text)
    - But extraction shows "✗" or "⚠"
  Explanation: OCR format differs from pattern expectations
  Action: 
    1. Copy the actual OCR text format from diagnostic output
    2. Share with me: "Here's what TRADE LICENSE looks like in OCR: [text]"
    3. I'll rewrite the pattern to match

**Scenario 3: Extraction working but only 4 fields**
  Indicators:
    - Diagnostic shows 10+ fields extracted
    - But UI shows only 4
  Explanation: Display/merge logic issue, not extraction issue
  Action: Check verification results JSON to see all extracted fields


WHAT TO SHARE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

After running the diagnostic, share:

1. **Full diagnostic output** (copy entire output)

2. **Specific problem example** (if fields not extracting):
   "Field: trade_license
    Label found in text: YES (I see 'TRADE LICENSE NO')
    But extraction shows: ✗ NOT FOUND
    Raw OCR text: [paste the actual text that has the license number]"

3. **Which fields ARE working:**
   "These 4 fields extract correctly: full_name, vat, rera_no, trade_license_no"

4. **Which fields are AVAILABLE but failing:**
   "These show ⚠ AVAILABLE BUT NOT EXTRACTED: bank_name, bank_account_name"


QUICK TEST (While waiting)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Also try running verification directly to see all extracted fields:

```bash
cd /home/orion/Desktop/broker-verify

bv verify \
  -o '/home/orion/Downloads/N CAPITAL Real Estate/agency.yaml' \
  -d '/home/orion/Downloads/N CAPITAL Real Estate/screen_*.png' \
  -d '/home/orion/Downloads/N CAPITAL Real Estate/*.pdf' \
  -O /tmp/test_results.json

# View extracted agency data
jq '.agency' /tmp/test_results.json

# View all extracted fields (with source)
jq '.sources' /tmp/test_results.json
```

This will show which fields were extracted and from which document.


NEXT STEPS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

1. ✓ Run diagnostic: `uv run python diagnose_ncapital_screenshots.py`
2. ✓ Share output with me
3. I'll identify the problem and provide specific fixes
4. Test fixes
5. Deploy when working

Your screenshots are the key to understanding and fixing this. The diagnostic
will show exactly what format the OCR is in, and I can build patterns that
match that format precisely.
