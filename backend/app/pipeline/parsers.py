"""Deterministic document classification and field parsing.

Regexes tolerate OCR artefacts (missing spaces, line breaks between label and
value). Each extracted value keeps provenance: method, page, the raw snippet,
and a confidence. If a field is not found it is simply absent — never guessed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime

from app.pipeline.extraction import ExtractedText

_S = r"\s*"  # optional whitespace — OCR frequently drops spaces


def lbl(*words: str) -> str:
    """'Account', 'Holder', 'Name' -> regex matching with or without spaces."""
    return _S.join(re.escape(w) for w in words)


@dataclass
class FieldValue:
    field: str
    value: str
    confidence: float
    method: str        # text-layer | ocr | llm-assisted
    page: int
    snippet: str       # short raw text the value came from (for provenance)


# ------------------------------------------------------------------ classify
_KEYWORDS = {
    "COI": ["CERTIFICATEOFINCORPORATION", "CORPORATEIDENTITYNUMBER", "ISINCORPORATED", "REGISTRAROFCOMPANIES"],
    "GST_CERT": ["GSTREG06", "GOODSANDSERVICESTAX", "PRINCIPALPLACEOFBUSINESS", "REGISTRATIONCERTIFICATE",
                 "DATEOFLIABILITY"],
    "BANK_PROOF": ["ACCOUNTHOLDER", "IFSC", "ACCOUNTNUMBER", "CURRENTACCOUNT", "CANCELLEDCHEQUE",
                   "BANKACCOUNTCONFIRMATION"],
}


def compact(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def classify(text: str) -> tuple[str, dict[str, int]]:
    c = compact(text)
    scores = {t: sum(1 for k in kws if k in c) for t, kws in _KEYWORDS.items()}
    best = max(scores, key=scores.get)
    return (best if scores[best] >= 2 else "UNKNOWN"), scores


# ------------------------------------------------------------------ helpers
_MONTHS = {m: i for i, m in enumerate(
    ["JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE", "JULY", "AUGUST", "SEPTEMBER", "OCTOBER",
     "NOVEMBER", "DECEMBER"], start=1)}


def parse_date(raw: str) -> date | None:
    raw = raw.strip()
    m = re.search(r"(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})", raw)
    if m:
        try:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        except ValueError:
            return None
    m = re.search(r"(\d{1,2})\s*(?:st|nd|rd|th)?\s*day\s*of\s*([A-Za-z]+)\s*(\d{4})", raw, re.I)
    if m and m.group(2).upper() in _MONTHS:
        try:
            return date(int(m.group(3)), _MONTHS[m.group(2).upper()], int(m.group(1)))
        except ValueError:
            return None
    return None


def _clean_value(v: str) -> str:
    v = re.sub(r"\s+", " ", v).strip(" .:;,-\t")
    return v


def _find(text: str, pattern: str, flags=re.I | re.S) -> tuple[str, str] | None:
    m = re.search(pattern, text, flags)
    if not m:
        return None
    return m.group(1), m.group(0)[:160]


def _page_of(ext: ExtractedText, snippet: str) -> tuple[int, str, float]:
    for p in ext.pages:
        if snippet[:30] in p.text:
            return p.page, p.method, p.confidence
    first = ext.pages[0] if ext.pages else None
    return (first.page, first.method, first.confidence) if first else (1, "text-layer", 1.0)


GSTIN_ANY = r"\b([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z])\b"
CIN_ANY = r"\b([LU][0-9]{5}[A-Z]{2}[0-9]{4}[A-Z]{3}[0-9]{6})\b"
PAN_ANY = r"\b([A-Z]{3}[ABCFGHLJPT][A-Z][0-9]{4}[A-Z])\b"
IFSC_ANY = r"\b([A-Z]{4}0[A-Z0-9]{6})\b"

# (field, primary regex, fallback regex or None, post-processor)
_RULES: dict[str, list[tuple]] = {
    "COI": [
        ("company_name", lbl("certify", "that") + r"\s*(?:M/s\.?\s*)?(.+?)" + _S + lbl("is", "incorporated"), None, _clean_value),
        ("cin", lbl("Corporate", "Identity", "Number") + r".{0,40}?" + CIN_ANY.replace(r"\b", "", 1), CIN_ANY, None),
        ("pan", lbl("Permanent", "Account", "Number") + r".{0,40}?" + PAN_ANY.replace(r"\b", "", 1), None, None),
        ("incorporation_date", lbl("incorporated", "on") + r"\s*(?:this)?\s*(.{0,40}?\d{4})", None, "date"),
        ("registered_address", lbl("Registered", "Office", "Address") + r"\s*:?\s*(.+?)(?:\n\s*\n|Given" + _S + "under|$)", None, _clean_value),
    ],
    "GST_CERT": [
        ("gstin", lbl("Registration", "Number") + r"\s*:?\s*" + GSTIN_ANY.replace(r"\b", "", 1), GSTIN_ANY, None),
        # Values can wrap over several lines inside the table: capture up to the next row label.
        ("legal_name", lbl("Legal", "Name") + r"\s*:?\s*(.+?)(?=\n\s*\d\.\s*\n|" + lbl("Trade", "Name") + ")", None, _clean_value),
        ("trade_name", lbl("Trade", "Name") + r"(?:,?\s*if\s*any)?\s*:?\s*(.+?)(?=\n\s*\d\.\s*\n|" + lbl("Constitution") + ")", None, _clean_value),
        ("principal_address", lbl("Principal", "Place", "of", "Business") + r"\s*:?\s*(.+?)(?:\n\s*\d\.\s*\n|" + lbl("Date", "of", "Liability") + ")", None, _clean_value),
        ("registration_date", lbl("Date", "of", "Liability") + r"\s*:?\s*\n?\s*(\d{1,2}/\d{1,2}/\d{4})", None, "date"),
    ],
    "BANK_PROOF": [
        ("account_holder", lbl("Account", "Holder", "Name") + r"\s*:?\s*([^\n]+)", None, _clean_value),
        ("account_number", lbl("Account") + r"\s*(?:Number|No\.?)\s*:?\s*([0-9][0-9 ]{7,24}[0-9])", None,
         lambda v: re.sub(r"\D", "", v)),
        ("ifsc", lbl("IFSC") + r"(?:\s*Code)?\s*:?\s*" + IFSC_ANY.replace(r"\b", "", 1), IFSC_ANY, None),
        ("bank_name", lbl("Bank", "Name") + r"\s*:?\s*([^\n]+)", None, _clean_value),
        ("letter_date", r"\bDate\s*:?\s*(\d{1,2}/\d{1,2}/\d{4})", None, "date"),
    ],
}


def parse_fields(doc_type: str, ext: ExtractedText) -> dict[str, FieldValue]:
    text = ext.text
    out: dict[str, FieldValue] = {}
    for field, primary, fallback, post in _RULES.get(doc_type, []):
        hit, quality = _find(text, primary), 1.0
        if not hit and fallback:
            hit, quality = _find(text, fallback, re.S), 0.85
        if not hit:
            continue
        raw, snippet = hit
        if post == "date":
            d = parse_date(raw)
            if not d:
                continue
            value = d.isoformat()
        elif callable(post):
            value = post(raw)
        else:
            value = raw.strip().upper()
        if not value or value.upper() in {"NA", "N/A", "-", "NIL", "NONE"}:
            continue
        page, method, page_conf = _page_of(ext, snippet)
        out[field] = FieldValue(field, value, round(page_conf * quality, 3), method, page,
                                re.sub(r"\s+", " ", snippet).strip())
    return out


def iso_to_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None
