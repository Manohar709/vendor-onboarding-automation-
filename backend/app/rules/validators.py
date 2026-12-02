"""Deterministic format validators for Indian vendor identifiers.

IMPORTANT: every function here checks *format* (and checksum where one exists).
A valid format is NOT proof that the identifier is registered or genuine —
no government registry is called. The UI labels these checks accordingly.
"""
from __future__ import annotations

import re

_GST_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"

# GST state codes -> (state name, 2-letter code used inside a CIN)
STATES: dict[str, tuple[str, str]] = {
    "01": ("Jammu and Kashmir", "JK"),
    "03": ("Punjab", "PB"),
    "06": ("Haryana", "HR"),
    "07": ("Delhi", "DL"),
    "08": ("Rajasthan", "RJ"),
    "09": ("Uttar Pradesh", "UP"),
    "19": ("West Bengal", "WB"),
    "23": ("Madhya Pradesh", "MP"),
    "24": ("Gujarat", "GJ"),
    "27": ("Maharashtra", "MH"),
    "29": ("Karnataka", "KA"),
    "30": ("Goa", "GA"),
    "32": ("Kerala", "KL"),
    "33": ("Tamil Nadu", "TN"),
    "36": ("Telangana", "TG"),
}
STATE_NAME_TO_GST = {name.upper(): code for code, (name, _) in STATES.items()}

GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
PAN_RE = re.compile(r"^[A-Z]{3}[ABCFGHLJPT][A-Z][0-9]{4}[A-Z]$")
IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")
CIN_RE = re.compile(r"^[LU][0-9]{5}[A-Z]{2}[0-9]{4}[A-Z]{3}[0-9]{6}$")
ACCOUNT_RE = re.compile(r"^[0-9]{9,18}$")
PIN_RE = re.compile(r"^[1-9][0-9]{5}$")
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$")


def clean_id(value: str | None) -> str:
    """Uppercase and strip whitespace/separators that people commonly type."""
    return re.sub(r"[\s\-./]", "", (value or "")).upper()


def gstin_checksum_char(first14: str) -> str:
    total = 0
    for i, ch in enumerate(first14):
        product = _GST_CHARS.index(ch) * (1 if i % 2 == 0 else 2)
        total += product // 36 + product % 36
    return _GST_CHARS[(36 - total % 36) % 36]


def validate_gstin(value: str | None) -> tuple[bool, str]:
    v = clean_id(value)
    if not v:
        return False, "GSTIN is missing"
    if len(v) != 15:
        return False, f"GSTIN must be 15 characters (got {len(v)})"
    if not GSTIN_RE.match(v):
        return False, "GSTIN does not follow the pattern 2-digit state + PAN + entity + 'Z' + check character"
    if v[:2] not in STATES:
        return False, f"GSTIN state code '{v[:2]}' is not a recognised state code"
    if not PAN_RE.match(v[2:12]):
        return False, "The PAN embedded in the GSTIN is not a valid PAN format"
    expected = gstin_checksum_char(v[:14])
    if v[14] != expected:
        return False, "GSTIN check character is wrong (likely a typo or fabricated number)"
    return True, "GSTIN format and checksum are valid"


def validate_pan(value: str | None) -> tuple[bool, str]:
    v = clean_id(value)
    if not v:
        return False, "PAN is missing"
    if not PAN_RE.match(v):
        return False, "PAN must be 5 letters, 4 digits, 1 letter (e.g. AAACX1234X)"
    if v[3] != "C":
        return False, f"PAN holder type '{v[3]}' is not 'C' (company); this onboarding flow is for companies"
    return True, "PAN format is valid for a company"


def validate_ifsc(value: str | None) -> tuple[bool, str]:
    v = clean_id(value)
    if not v:
        return False, "IFSC is missing"
    if not IFSC_RE.match(v):
        return False, "IFSC must be 4 letters + '0' + 6 alphanumerics (11 characters)"
    return True, "IFSC format is valid"


def validate_cin(value: str | None) -> tuple[bool, str]:
    v = clean_id(value)
    if not v:
        return False, "CIN is missing"
    if not CIN_RE.match(v):
        return False, "CIN must be 21 characters: L/U + 5 digits + state + year + type + 6 digits"
    return True, "CIN format is valid"


def validate_account_number(value: str | None) -> tuple[bool, str]:
    v = clean_id(value)
    if not v:
        return False, "Bank account number is missing"
    if not ACCOUNT_RE.match(v):
        return False, "Bank account number must be 9–18 digits"
    return True, "Account number format is valid"


def validate_email(value: str | None) -> tuple[bool, str]:
    v = (value or "").strip()
    if not v:
        return False, "Email is missing"
    if not EMAIL_RE.match(v):
        return False, "Email address is not valid"
    return True, "Email format is valid"


def normalize_phone(value: str | None) -> str:
    digits = re.sub(r"\D", "", value or "")
    if digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    if digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]
    return digits


def validate_phone(value: str | None) -> tuple[bool, str]:
    if not (value or "").strip():
        return False, "Phone number is missing"
    d = normalize_phone(value)
    if len(d) == 10 and d[0] in "6789":
        return True, "Indian mobile number format is valid"
    if len(d) == 10 and d[0] in "1234":  # landline with STD code
        return True, "Indian landline number format is valid"
    return False, "Phone must be a 10-digit Indian number (optionally prefixed +91)"


def validate_pin(value: str | None) -> tuple[bool, str]:
    v = clean_id(value)
    if not v:
        return False, "PIN code is missing"
    if not PIN_RE.match(v):
        return False, "PIN code must be 6 digits"
    return True, "PIN code format is valid"


def mask(value: str | None, keep_start: int = 0, keep_end: int = 4) -> str | None:
    """Mask an identifier for display/logging, e.g. 123456789012 -> ••••••••9012."""
    if value is None:
        return None
    v = clean_id(value)
    if len(v) <= keep_start + keep_end:
        return "•" * len(v)
    return v[:keep_start] + "•" * (len(v) - keep_start - keep_end) + v[len(v) - keep_end:]


# Masking policy per sensitive field. Everything else is shown as-is.
MASK_RULES: dict[str, tuple[int, int]] = {
    "account_number": (0, 4),
    "pan": (0, 4),
    "gstin": (2, 4),
}


def mask_field(field: str, value: str | None) -> str | None:
    if field in MASK_RULES and value:
        return mask(value, *MASK_RULES[field])
    return value
