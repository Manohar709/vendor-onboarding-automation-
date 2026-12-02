"""THE onboarding policy — every threshold, required item and outcome lives here.

Changing what blocks / escalates / rejects a vendor means editing this file only.
The decision engine (app/pipeline/decision.py) reads CHECKS[code].on_fail and
never hard-codes an outcome.
"""
from __future__ import annotations

from dataclasses import dataclass

POLICY_VERSION = "IN-2026.12-v1"

# ---------------------------------------------------------------- documents
DOC_TYPES: dict[str, str] = {
    "COI": "Certificate of Incorporation",
    "GST_CERT": "GST Registration Certificate (Form GST REG-06)",
    "BANK_PROOF": "Bank Account Confirmation Letter / Cancelled Cheque",
}
REQUIRED_DOCS = ["COI", "GST_CERT", "BANK_PROOF"]
# The GST certificate lists the principal place of business, so it doubles as
# address proof (see DECISIONS.md D-007); no separate utility bill is required.

ALLOWED_EXTENSIONS = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
MAX_PAGES = 10

# Fields we try to extract per document type.
DOC_FIELDS: dict[str, list[str]] = {
    "COI": ["company_name", "cin", "pan", "incorporation_date", "registered_address"],
    "GST_CERT": ["legal_name", "trade_name", "gstin", "principal_address", "registration_date"],
    "BANK_PROOF": ["account_holder", "account_number", "ifsc", "bank_name", "letter_date"],
}
# A readable document missing one of these fields cannot be cross-checked.
KEY_FIELDS: dict[str, list[str]] = {
    "COI": ["company_name", "cin"],
    "GST_CERT": ["legal_name", "gstin"],
    "BANK_PROOF": ["account_holder", "account_number", "ifsc"],
}

# ---------------------------------------------------------------- form
REQUIRED_FORM_FIELDS: dict[str, str] = {
    "legal_name": "Legal company name",
    "cin": "Corporate Identification Number (CIN)",
    "pan": "Company PAN",
    "gstin": "GSTIN",
    "address_line": "Registered address",
    "city": "City",
    "state": "State",
    "pincode": "PIN code",
    "contact_name": "Contact person",
    "contact_email": "Contact email",
    "contact_phone": "Contact phone",
    "bank_account_holder": "Bank account holder name",
    "bank_account_number": "Bank account number",
    "bank_ifsc": "IFSC code",
}

# ---------------------------------------------------------------- thresholds
NAME_SIMILAR_THRESHOLD = 0.80      # >= : "similar" (still needs review), < : "different"
MIN_TEXT_CHARS = 40                # fewer extracted characters => unreadable
MIN_OCR_CONFIDENCE = 0.80          # mean OCR confidence below this => flag for review
BANK_PROOF_MAX_AGE_DAYS = 180

# ---------------------------------------------------------------- outcomes
PASS = "PASS"
WARN = "WARN"
FAIL = "FAIL"
SKIP = "SKIP"   # check could not run (input missing) — never affects the decision

# What a FAILED check does to the case
VENDOR = "PENDING_VENDOR"   # vendor must supply / correct something
REVIEW = "PENDING_REVIEW"   # a procurement reviewer must look at it
REJECT = "REJECT"           # hard-failure policy
NONE = "NONE"               # informational only


@dataclass(frozen=True)
class CheckDef:
    title: str
    category: str      # COMPLETENESS | DOCUMENT | FIELD | CONSISTENCY | DUPLICATE | SYSTEM
    on_fail: str       # VENDOR | REVIEW | REJECT | NONE
    rationale: str     # why this outcome — shown to reviewers


CHECKS: dict[str, CheckDef] = {
    # A. completeness
    "FORM_REQUIRED_FIELDS": CheckDef("Required form fields present", "COMPLETENESS", VENDOR,
                                     "We cannot verify what was not provided; the vendor can fix this."),
    "DOC_REQUIRED": CheckDef("Required document uploaded", "COMPLETENESS", VENDOR,
                             "Each required document is the evidence for one part of the vendor's identity."),
    "CONTACT_EMAIL": CheckDef("Contact email format", "COMPLETENESS", VENDOR, "Needed for follow-up."),
    "CONTACT_PHONE": CheckDef("Contact phone format", "COMPLETENESS", VENDOR, "Needed for call-back verification."),
    # B. documents
    "DOC_FILE_VALID": CheckDef("File type, size and integrity", "DOCUMENT", VENDOR,
                               "Unsupported, oversized or corrupt files cannot be processed."),
    "DOC_TYPE_MATCH": CheckDef("Document matches its upload slot", "DOCUMENT", VENDOR,
                               "A wrong document in a slot means the required evidence is still missing."),
    "DOC_READABLE": CheckDef("Document text could be read", "DOCUMENT", VENDOR,
                             "An unreadable scan cannot be checked; a clearer copy is needed."),
    "DOC_KEY_FIELDS": CheckDef("Key fields found in document", "DOCUMENT", REVIEW,
                               "The document was readable but a key field could not be located with confidence; "
                               "a reviewer should read it rather than the system guessing."),
    "OCR_CONFIDENCE": CheckDef("OCR confidence", "DOCUMENT", REVIEW,
                               "Low-confidence OCR may have misread digits in identifiers."),
    "BANK_PROOF_RECENT": CheckDef("Bank proof issued within 180 days", "DOCUMENT", VENDOR,
                                  "Stale bank letters may describe closed or changed accounts."),
    # C. field formats (format only — NOT registry verification)
    "GSTIN_FORMAT": CheckDef("GSTIN format & checksum", "FIELD", VENDOR,
                             "A failed checksum almost always means a typo; ask the vendor to correct it."),
    "PAN_FORMAT": CheckDef("PAN format (company)", "FIELD", VENDOR, "Typo or wrong entity type."),
    "CIN_FORMAT": CheckDef("CIN format", "FIELD", VENDOR, "Typo in the company registration number."),
    "IFSC_FORMAT": CheckDef("IFSC format", "FIELD", VENDOR, "Payments cannot be routed with an invalid IFSC."),
    "ACCOUNT_FORMAT": CheckDef("Account number format", "FIELD", VENDOR, "Must be 9–18 digits."),
    "PIN_FORMAT": CheckDef("PIN code format", "FIELD", VENDOR, "Address cannot be matched without a PIN code."),
    "GSTIN_PAN_LINK": CheckDef("GSTIN contains the company PAN", "FIELD", REVIEW,
                               "A GSTIN embeds its holder's PAN. If they differ, the GSTIN may belong to someone else."),
    "GSTIN_STATE": CheckDef("GSTIN state matches registered state", "FIELD", REVIEW,
                            "Registration in another state can be legitimate (branch) but needs a human to confirm."),
    "PAN_NAME_INITIAL": CheckDef("PAN 5th letter matches name", "FIELD", NONE,
                                 "For companies the 5th PAN character is usually the name's first letter; "
                                 "a mismatch is a weak signal only."),
    # D. cross-document consistency
    "NAME_COI": CheckDef("Legal name: form vs incorporation certificate", "CONSISTENCY", REVIEW,
                         "The legal name must be exactly the registered name."),
    "NAME_GST": CheckDef("Legal name: form vs GST certificate", "CONSISTENCY", REVIEW,
                         "The GST registration must be held by the same legal entity."),
    "NAME_BANK": CheckDef("Bank account holder vs legal name", "CONSISTENCY", REVIEW,
                          "Paying an account held by a different party is the most common onboarding fraud "
                          "pattern. Never auto-approved; a reviewer must confirm."),
    "GSTIN_DOC": CheckDef("GSTIN: form vs GST certificate", "CONSISTENCY", VENDOR,
                          "The certificate must be for the GSTIN being onboarded."),
    "GST_CERT_TAXPAYER": CheckDef("GST certificate issued to this company", "CONSISTENCY", REJECT,
                                  "The GSTIN on the certificate embeds a different PAN, i.e. it is issued to a "
                                  "different legal taxpayer. Under policy this is an identity conflict, not a typo."),
    "PAN_DOC": CheckDef("PAN: form vs incorporation certificate", "CONSISTENCY", REVIEW,
                        "PAN on the certificate should match the PAN declared."),
    "CIN_DOC": CheckDef("CIN: form vs incorporation certificate", "CONSISTENCY", VENDOR,
                        "CIN declared must be the one on the certificate."),
    "ACCOUNT_DOC": CheckDef("Account number: form vs bank proof", "CONSISTENCY", VENDOR,
                            "Payment details must be evidenced by the bank document."),
    "IFSC_DOC": CheckDef("IFSC: form vs bank proof", "CONSISTENCY", VENDOR,
                         "Payment details must be evidenced by the bank document."),
    "ADDRESS_GST": CheckDef("Address: form vs GST principal place of business", "CONSISTENCY", REVIEW,
                            "Address differences may be an old address or a different entity."),
    # E. duplicates (against the internal vendor master)
    "DUP_GSTIN": CheckDef("GSTIN not already an active vendor", "DUPLICATE", REJECT,
                          "Creating a second vendor record for the same GSTIN causes duplicate payments. "
                          "Changes to an existing vendor go through the change-request process."),
    "DUP_BANK_ACCOUNT": CheckDef("Bank account not used by another vendor", "DUPLICATE", REJECT,
                                 "A bank account already belonging to a different vendor is a payment-redirection "
                                 "fraud signal. Hard failure under policy."),
    "DUP_PAN": CheckDef("PAN not linked to another vendor record", "DUPLICATE", REVIEW,
                        "Same PAN with a different GSTIN usually means a branch registration of an existing "
                        "vendor; a reviewer decides whether to link or create."),
    "REPEAT_SUBMISSION": CheckDef("Previous submissions for this GSTIN", "DUPLICATE", NONE,
                                  "Shown for context only; it does not change the decision, so re-running a case "
                                  "is deterministic."),
    # system
    "SYSTEM_ERROR": CheckDef("Processing completed without errors", "SYSTEM", REVIEW,
                             "If any stage fails unexpectedly the case is never auto-approved."),
}

STATUS_APPROVED = "APPROVED"
STATUS_PENDING = "PENDING"
STATUS_REJECTED = "REJECTED"
STATUS_PROCESSING = "PROCESSING"
