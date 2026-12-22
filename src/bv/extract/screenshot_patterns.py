"""Ultra-flexible extraction patterns for screenshot OCR.

Screenshots have unpredictable formatting - this module provides patterns
that handle multiple format variations:
- Form labels on same or separate lines
- Table formats with pipes or columns
- Irregular spacing and line breaks
- Multi-line values
- Different field order
"""

import re
from typing import Any

# Ultra-flexible patterns handling multiple format variations
SCREENSHOT_PATTERNS = {
    "full_name": [
        r"(?:company\s+name|business\s+name|legal\s+name|name)[:\s|]+\s*([A-Z][A-Za-z0-9&.,'\-\s]{5,150})(?=\n|$|\||company|trade|license|registration)",
        r"(?:company\s+name|business\s+name|legal\s+name)[|\s]+([A-Z][A-Za-z0-9&.,'\-\s]{5,150})",
        r"([A-Z][A-Za-z0-9&.,'\-\s]{8,100}?)\s+(?:L\.?L\.?C|LLC|WLL|FZE|DMCC|PJSC|Limited|Ltd\.?)",
        r"^([A-Z][A-Z\s&.,'\-]{8,100}?)\s*$",
    ],
    "address": [
        r"(?:address|mailing\s+address|location|office)[:\s|]+\s*([A-Za-z0-9\s,.\-#]{10,200})(?=\n\n|\nphone|\nemail|\ncity|\ncountry|\nemiraate|\n\n|$)",
        r"(?:office|unit|building|street)[:\s|]+([A-Za-z0-9\s,.\-#]+?)(?:\n[A-Za-z0-9]|$)",
        r"((?:office|unit|building)[\s\d./#-]+(?:,\s*[A-Za-z\s]+)*(?:,\s*Dubai)?)",
    ],
    "trade_license": [
        r"(?:trade\s+lic(?:en[sc]e|\.?)|license\s+no\.?|lic\s+no\.?|tr\.?\s*lic|reg\s+no\.?)[:\s|]*\s*(\d{6,10})(?:\s|$|,|;)",
        r"(?:trade|license|lic)[:\s|.]*number[:\s|]*(\d{6,10})",
        r"(?<!.*license.*-)\b(\d{7})\b(?!-\d)",
    ],
    "trade_license_expiry": [
        r"(?:expiry|exp\.?|expiration|exp\.?\s+date|validity)[:\s|]*\s*(\d{1,2}[/\-]\d{1,2}[/\-]\d{4})(?:\s|$|,|;)",
        r"(?:license|lic|trade)\s+(?:expiry|expiration|exp|validity)[:\s|]*(\d{1,2}[/\-]\d{1,2}[/\-]\d{4})",
    ],
    "vat": [
        r"(?:vat|tax\s+id|tax\.?.*id|vat\s+no\.?)[:\s|]*\s*(\d{15})(?:\s|$|,|;)",
        r"\b(\d{15})\b",
    ],
    "rera_no": [
        r"(?:rera|registration|reg\.?|broker\s+card|brn\.?\s*card)[:\s|.]*(?:no\.?|number|id|card|registration)?[:\s|]*\s*(\d{4,12})(?:\s|$|,|;)",
        r"(?:rera.*?)?(\d{4,12})(?=.*?rera|$)",
    ],
    "rera_expiry": [
        r"(?:rera|registration)\s+(?:expiry|expiration|exp|validity|exp\.?.*date)[:\s|]*\s*(\d{1,2}[/\-]\d{1,2}[/\-]\d{4})(?:\s|$|,|;)",
        r"(?:expiry|exp\.?)[:\s|]*\s*(\d{1,2}[/\-]\d{1,2}[/\-]\d{4})(?=.*rera|$)",
    ],
    "brn_no": [
        r"(?:brn|card\s+no\.?|registration\s+no\.?|broker\s+registration)[:\s|]*\s*(\d{4,10})(?:\s|$|,|;)",
        r"(?:brn\s+)?(\d{4,10})(?=.*(?:brn|card|registration)|$)",
    ],
    "brn_expiry": [
        r"(?:brn|card)\s+(?:expiry|expiration|exp|validity)[:\s|]*\s*(\d{1,2}[/\-]\d{1,2}[/\-]\d{4})(?:\s|$|,|;)",
        r"(?:expiry|exp\.?)[:\s|]*\s*(\d{1,2}[/\-]\d{1,2}[/\-]\d{4})(?=.*(?:brn|card)|$)",
    ],
    "bank_name": [
        r"(?:bank\s+name|bank)[:\s|]*\s*([A-Z][A-Za-z\s&]+?(?:Bank|BANK|PJSC|NBD|FAB|ADIB|CBD))(?:\s|$|,|;|\n)",
        r"\b((?:Emirates\s+NBD|FAB|ADIB|CBD|RAK\s+Bank|ADCB|Abu\s+Dhabi\s+Islamic|First\s+Abu\s+Dhabi|Commercial\s+Bank\s+of\s+Dubai|DIB|Mashreq|Dubai\s+Islamic\s+Bank|ENBD))\b",
    ],
    "bank_account_name": [
        r"(?:account\s+name|account\s+holder|account\s+held|holder)[:\s|]*\s*([A-Z][A-Za-z0-9&.,'\-\s]{5,150})(?=\n|$|,|;|account\s+no|iban)",
        r"([A-Z][A-Za-z0-9&.,'\-\s]{8,150}?)\s+(?:account\s+)?(?:no\.?|number|a/c)\s*[:\s|]*\d{6,18}",
    ],
    "bank_account_no": [
        r"(?:account\s+no\.?|account\s+number|a/c\s+no\.?|account\s+with)[:\s|]*\s*(\d{6,18})(?:\s|$|,|;)",
        r"\b(\d{15,18})\b",
    ],
    "iban": [
        r"(?:iban)[:\s|]*\s*(AE\s?\d{20,24})(?:\s|$|,|;)",
        r"\b(AE\s?\d{20,24})\b",
    ],
    "swift": [
        r"(?:swift|swift\s+code|bic)[:\s|]*\s*([A-Z]{4}AE[A-Z0-9]{2,6})(?:\s|$|,|;)",
        r"\b([A-Z]{4}AE[A-Z0-9]{2,6})\b",
    ],
    "bank_branch": [
        r"(?:branch|branch\s+name)[:\s|]*\s*([A-Z][A-Za-z\s]{3,100}?\s+Branch)(?:\s|$|,|;|\n)",
        r"\b([A-Z][A-Za-z\s]{3,100}?\s+Branch)\b",
    ],
    "emirate": [
        r"(?:emirate|city|location|registration\s+city)[:\s|]*\s*(DUBAI|SHARJAH|AJMAN|ABU\s+DHABI|FUJAIRAH|RAS\s+AL\s+KHAIMAH|UMM\s+AL\s+QUWAIN)(?:\s|$|,|;)",
        r"\b(DUBAI|SHARJAH|AJMAN|ABU\s+DHABI|FUJAIRAH|RAS\s+AL\s+KHAIMAH|UMM\s+AL\s+QUWAIN)\b",
    ],
    "position": [
        r"(?:designation|position|title|role|company\s+authorized)[:\s|]*\s*(OWNER|MANAGER|PARTNER|DIRECTOR|AUTHORIZED\s+SIGNATORY|CEO)(?:\s|$|,|;)",
        r"\b(OWNER|MANAGER|PARTNER|DIRECTOR|AUTHORIZED\s+SIGNATORY|CEO)\b",
    ],
}


def extract_field_from_screenshot(field: str, text: str) -> str | None:
    """Extract field value from screenshot OCR text using ultra-flexible patterns."""
    if not text or not text.strip():
        return None

    normalized = text.upper()
    patterns = SCREENSHOT_PATTERNS.get(field, [])
    if not patterns:
        return None

    for pattern in patterns:
        try:
            match = re.search(pattern, normalized, re.MULTILINE | re.IGNORECASE)
            if match:
                value = match.group(1) if match.groups() else match.group(0)
                value = value.strip().strip('"\'-:|').strip()
                if value and len(value) > 2 and not value.startswith(('AND', 'THE', 'FOR', 'WITH')):
                    return value
        except re.error:
            continue

    return None


def improve_screenshot_extraction(ocr_text: str) -> dict[str, Any]:
    """Extract all available fields from screenshot OCR text."""
    results = {}

    fields = [
        "full_name", "address", "trade_license", "trade_license_expiry", "vat",
        "rera_no", "rera_expiry", "brn_no", "brn_expiry", "bank_name",
        "bank_account_name", "bank_account_no", "iban", "swift", "bank_branch",
        "emirate", "position",
    ]

    for field in fields:
        value = extract_field_from_screenshot(field, ocr_text)
        if value:
            results[field] = value

    return results
