# Deep Dive Analysis: Real Screenshot OCR Format

## What We Know From The JSON

From the verification report, I can see the actual OCR structure:

```
Document path: "/tmp/tmp3tmygwoy.png"
Markdown content (excerpt):
"Power of Attorney I, the undersigned HUAZHI DENG, China nationality, 
holding passport No. E46530858, In my personal capacity or any other capacity, 
do hereby authorize TONG WU, China Nationality, and holder of Passport number: 
EF1596840 and Emirates ID No.784-1991-9704217-1, to be my true and lawful attorney..."
```

This is a **Power of Attorney document**, not agency data.

## The Real Problem

The N CAPITAL "screenshots" in the data folder are likely:
1. **NOT Odoo form screenshots** - they're supporting documents (POA, ID, etc.)
2. **OR they're in a format we haven't seen yet**

The 4 fields being extracted are probably coming from the PDF registration form, not the screenshots.

## What We Need

To properly extract from screenshots, I need to know:

**Q1: What's in the N CAPITAL screenshots?**
   - Are they Odoo form screenshots? (If yes, what fields are visible?)
   - Are they supporting documents? (POA, ID, bank letters, etc.)
   - What's the actual text/format?

**Q2: Where should the missing data come from?**
   - The 11 missing fields (trade license, BRN, bank details, etc.) - are they:
     - In the Odoo screenshots?
     - In PDFs that aren't being parsed?
     - Supposed to be manually entered?

**Q3: Can you show me one screenshot's content?**
   - Either paste the raw OCR text
   - Or describe what you see: "It's a table with two columns..." 
   - Or share a sample field value

## Diagnostic Questions

1. When you open the N CAPITAL screenshots, what do you see?
   - Odoo form interface?
   - ID document?
   - Bank letter?
   - Something else?

2. For the missing 11 fields - are they visible in ANY of the screenshots?

3. If visible, what format are they in?
   - "FIELD NAME: Value" on one line?
   - "FIELD NAME\nValue" on separate lines?
   - Table with two columns?
   - Something else?

## Current Status

✗ 4 fields extracted (from PDF, not screenshots)
✗ 11 fields missing (not in screenshots, or format not matching)
✓ All code ready to work (just needs right patterns)

**Blocked**: Need actual screenshot format/content to build correct patterns.
