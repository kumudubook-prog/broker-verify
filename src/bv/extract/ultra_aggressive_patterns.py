"""Ultra-aggressive extraction patterns - maximum flexibility for ANY format."""

import re
from typing import Any

# Extreme flexibility: match ANY text that looks like it might be a field value
# These patterns prioritize recall (catching everything) over precision
ULTRA_AGGRESSIVE_PATTERNS = {
    "full_name": [
        # Any line with 2+ words, all caps or title case, 10+ chars, with company markers
        r"([A-Z][A-Za-z0-9&.,'\-\s]{10,150}?)\s+(?:L\.?L\.?C|LLC|WLL|FZE|DMCC|PJSC|LTD|Limited)",
        # Capital text followed by company suffix
        r"^([A-Z][A-Z\s&.,'\-]{8,150})$",
        # After label, any capitalized text 10+ chars
        r"(?:(?:company|business|legal|firm)\s+(?:name|named))[:\s\n|]+([A-Z][A-Za-z0-9&.,'\-\s]{8,150})(?=\n|$|,|;)",
    ],

    "trade_license": [
        # 6-10 digit number after any license-like label
        r"(?:license|licen[sc]e|lic|reg|registration|no\.?|number)[:\s\n|]+(?:[A-Za-z]+\s+)*(\d{6,10})",
        # Standalone 7-digit number (less reliable)
        r"\b(\d{7})\b",
        # Number in context of license
        r"(?:trade|license).*?(\d{6,10})",
    ],

    "vat": [
        # 15-digit number (likely VAT)
        r"\b(\d{15})\b",
        # After VAT label
        r"(?:vat|tax|registration)[:\s\n|]+(\d{15})",
    ],

    "rera_no": [
        # 4-12 digit number after rera/registration label
        r"(?:rera|registration|reg|reg\.?|card|broker)[:\s\n|]+(?:[A-Za-z]+\s+)*(\d{4,12})",
        # Number near RERA text
        r"(?:rera.*?)(\d{4,12})",
    ],

    "brn_no": [
        # 4-10 digit number after BRN label
        r"(?:brn|card|registration)[:\s\n|]+(?:[A-Za-z]+\s+)*(\d{4,10})",
        # Number near BRN text
        r"(?:brn.*?)(\d{4,10})",
    ],

    "bank_name": [
        # Known UAE bank names (exact match)
        r"\b(COMMERCIAL\s+BANK\s+OF\s+DUBAI|CBD|Emirates\s+NBD|ENBD|FAB|ADIB|DIB|Mashreq|RAK\s+Bank|ADCB)\b",
        # After bank name label: any text with Bank keyword
        r"(?:bank\s+name)[:\s\n|]+([A-Z][A-Za-z\s&]+?Bank[A-Za-z\s&]*?)(?=\n|$|,|;|ACCOUNT)",
        # Title case with Bank keyword
        r"([A-Z][A-Za-z\s&]+Bank[A-Za-z\s&]*?)(?:\s+(?:Of|&)\s+[A-Z][A-Za-z]+)?(?=\n|$|,|;)",
    ],

    "bank_account_name": [
        # After account name label: any title case 8+ chars
        r"(?:account\s+name|account\s+holder)[:\s\n|]+([A-Z][A-Za-z0-9&.,'\-\s]{8,150})(?=\n|ACCOUNT|IBAN|$)",
        # Title case line before account number
        r"^([A-Z][A-Za-z0-9&.,'\-\s]{8,150})$(?=\s*(?:ACCOUNT|NO\.|A/C|IBAN))",
        # Before any account/number indicator
        r"([A-Z][A-Za-z0-9&.,'\-\s]{8,150})\s+(?:ACCOUNT|NO\.?|A/C|IBAN)",
    ],

    "bank_account_no": [
        # 6-18 digit number after account label
        r"(?:account\s+no\.?|account\s+number|a/c\s+no\.?)[:\s\n|]+(\d{6,18})",
        # Standalone 10-18 digit number
        r"\b(\d{10,18})\b",
    ],

    "iban": [
        # AE + 20-24 digits
        r"(AE\s?\d{20,24})",
        # After IBAN label
        r"(?:iban)[:\s\n|]+(AE\s?\d{20,24})",
    ],

    "swift": [
        # SWIFT code pattern
        r"([A-Z]{4}AE[A-Z0-9]{2,6})",
        # After SWIFT label
        r"(?:swift|swift\s+code|bic)[:\s\n|]+([A-Z]{4}AE[A-Z0-9]{2,6})",
    ],

    "bank_branch": [
        # Any title case with BRANCH keyword
        r"([A-Z][A-Za-z\s]{3,100}?\s+BRANCH)",
        # After branch label
        r"(?:branch|branch\s+name)[:\s\n|]+([A-Z][A-Za-z\s]{3,100}?\s+BRANCH)",
    ],

    "emirate": [
        # UAE emirate names (exact)
        r"\b(DUBAI|ABU\s+DHABI|SHARJAH|AJMAN|FUJAIRAH|RAS\s+AL\s+KHAIMAH|UMM\s+AL\s+QUWAIN)\b",
    ],

    "address": [
        # After address label: any mixed case text 10+ chars before next label
        r"(?:address|location|office)[:\s\n|]+([A-Za-z0-9\s,.\-#]{10,200})(?=\n\n|\nphone|\nemail|\nbank|\nemiraate|$)",
        # Multi-line address segments
        r"(?:office|unit|building)[\s\d./#-]+[,\s]+([A-Za-z\s,.\-]+)(?:\n|$)",
    ],

    "position": [
        # Known positions
        r"\b(OWNER|MANAGER|DIRECTOR|PARTNER|AUTHORIZED\s+SIGNATORY|CEO)\b",
    ],

    "trade_license_expiry": [
        # Date after expiry label
        r"(?:expiry|exp|validity|expiration)[:\s\n|]+(\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{4})",
    ],

    "rera_expiry": [
        # Date after RERA expiry label
        r"(?:rera.*?expiry|expiry.*?rera)[:\s\n|]+(\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{4})",
    ],

    "brn_expiry": [
        # Date after BRN expiry label
        r"(?:brn.*?expiry|expiry.*?brn)[:\s\n|]+(\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{4})",
    ],
}


def extract_field_ultra_aggressive(field: str, text: str) -> str | None:
    """Extract field using ultra-aggressive patterns. Prioritizes recall over precision."""
    if not text or not text.strip():
        return None

    text_upper = text.upper()
    patterns = ULTRA_AGGRESSIVE_PATTERNS.get(field, [])

    if not patterns:
        return None

    for pattern in patterns:
        try:
            match = re.search(pattern, text_upper, re.MULTILINE | re.IGNORECASE)
            if match:
                # Get first group if exists, otherwise entire match
                value = match.group(1) if match.groups() else match.group(0)
                # Clean aggressively
                value = value.strip().strip('"\'-:|,;').strip()
                # Reject only the most obvious false positives
                if value and len(value) > 2:
                    if not value.startswith(('AND', 'OR', 'THE', 'FOR', 'WITH', 'FROM')):
                        return value
        except (re.error, IndexError):
            continue

    return None
