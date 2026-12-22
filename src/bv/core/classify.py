"""Document type inference shared by the verification engine and extraction."""
from __future__ import annotations

import re
from pathlib import Path

from bv.core.models import ParsedDoc
from bv.core.text import doc_text

TYPE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "trade_license": ("trade license", "trade licence", "commercial license", "business license", "commercial licence"),
    "passport": ("passport",),
    "emirates_id": ("emirates id", "emirates-id", "eid", "emirates identity", "resident identity card"),
    "tenancy_contract": ("tenancy", "lease", "ejari", "tenancy contract"),
    "bank_letter": ("bank letter", "bank reference", "bank certificate", "iban certificate", "iban letter"),
    "bank_statement": ("bank statement", "account statement"),
    "vat_certificate": ("vat certificate", "vat registration", "tax certificate", "value added tax"),
    "rera_card": ("rera", "broker card", "brn", "brokercard"),
    "poa": ("power of attorney", "poa"),
    "utility_bill": ("utility bill", "electricity bill", "water bill", "dewa"),
    "agency_registration_form": ("agency registration form", "arf", "agency registration"),
    "rera_certificate": (
        "rera certificate", "real estate office registration", "real estate registration certificate",
        "office registration certificate",
    ),
    "moa_mou": ("moa", "mou", "memorandum of association", "share transfer", "amendment to the memorandum"),
    "vat_declaration_letter": ("vat declaration letter", "vat declaration", "declaration letter"),
}


def _matches(text: str, keyword: str) -> bool:
    """Word-boundary match; avoids 'lease' matching 'please' or 'eid' matching 'said'."""
    words = [re.escape(w) for w in keyword.split()]
    return re.search(r"(?<![a-z])" + r"\s+".join(words) + r"(?![a-z])", text, re.IGNORECASE) is not None


def classify_doc(doc: ParsedDoc) -> set[str]:
    """Infer the types of a single document from its filename and text."""
    filename = Path(doc.path).name.lower()
    content = doc_text(doc)
    found: set[str] = set()
    for doc_type, keywords in TYPE_KEYWORDS.items():
        if any(_matches(filename, kw) or _matches(content, kw) for kw in keywords):
            found.add(doc_type)
    return found


def classify_docs(docs: list[ParsedDoc]) -> dict[str, list[str]]:
    """Map each inferred document type to the paths of documents of that type."""
    doc_types: dict[str, list[str]] = {}
    for doc in docs:
        for doc_type in classify_doc(doc):
            doc_types.setdefault(doc_type, []).append(doc.path)
    return doc_types
