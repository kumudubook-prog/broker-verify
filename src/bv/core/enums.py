from enum import Enum


class Status(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    WARNING = "WARNING"
    NOT_INDICATED = "NOT_INDICATED"
    MANUAL = "MANUAL"
    MISSING_DOC = "MISSING_DOC"


class DocType(str, Enum):
    TRADE_LICENSE = "trade_license"
    RERA_CERTIFICATE = "rera_certificate"
    BROKER_CARD = "broker_card"
    VAT_CERTIFICATE = "vat_certificate"
    BANK_LETTER = "bank_letter"
    AGENCY_REGISTRATION_FORM = "arf"
    EMIRATES_ID = "emirates_id"
    PASSPORT = "passport"
    MOA = "moa"
    UNKNOWN = "unknown"
    DUPLICATE = "duplicate"
