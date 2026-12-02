"""Deterministic demo scenarios.

A scenario = a vendor form + a set of generated documents. Loading a scenario
calls the SAME submission service as the web form (app/services/submissions.py),
so the documents are uploaded, stored and processed exactly like a real vendor's.

All companies, people, banks and identifiers are fictional. Identifiers are
format-valid (so format checks behave realistically) but are synthetic.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from app.demo.documents import RENDERERS, to_scanned
from app.rules.validators import gstin_checksum_char


def gstin(state: str, pan: str, entity: str = "1") -> str:
    base = f"{state}{pan}{entity}Z"
    return base + gstin_checksum_char(base)


def _profile(**kw) -> dict:
    """Builds a consistent vendor profile; document fields default to the form values."""
    p = dict(kw)
    p["gstin"] = p.get("gstin") or gstin(p["state_code"], p["pan"])
    full_addr = f"{p['address_line']}, {p['city']}, {p['state']} {p['pincode']}"
    p.setdefault("coi_name", p["legal_name"])
    p.setdefault("coi_cin", p["cin"])
    p.setdefault("coi_pan", p["pan"])
    p.setdefault("coi_address", full_addr)
    p.setdefault("gst_legal_name", p["legal_name"].upper())
    p.setdefault("gst_trade_name", p.get("trade_name"))
    p.setdefault("gst_gstin", p["gstin"])
    p.setdefault("gst_address", full_addr)
    p.setdefault("bank_holder", p["legal_name"].upper())
    p.setdefault("bank_account", p["bank_account_number"])
    p.setdefault("bank_ifsc", p["bank_ifsc_code"])
    return p


def _form(p: dict) -> dict:
    return {
        "legal_name": p["legal_name"],
        "trade_name": p.get("trade_name") or "",
        "cin": p["cin"],
        "pan": p["pan"],
        "gstin": p["gstin"],
        "address_line": p["address_line"],
        "city": p["city"],
        "state": p["state"],
        "pincode": p["pincode"],
        "contact_name": p["contact_name"],
        "contact_email": p["contact_email"],
        "contact_phone": p["contact_phone"],
        "bank_account_holder": p["form_bank_holder"] if "form_bank_holder" in p else p["legal_name"],
        "bank_account_number": p["bank_account_number"],
        "bank_ifsc": p["bank_ifsc_code"],
        "bank_name": p["bank_name"],
    }


@dataclass
class DocSpec:
    slot: str                   # upload slot (what the vendor said it is)
    render: str                 # which document is actually rendered into the file
    variant: str = "pdf"        # pdf | scan-pdf | scan-png


@dataclass
class Scenario:
    key: str
    title: str
    summary: str
    expected_status: str
    demonstrates: str
    profile: dict
    docs: list[DocSpec] = field(default_factory=list)

    def form(self) -> dict:
        return _form(self.profile)

    def build_files(self, today: date | None = None) -> list[tuple[str, str, bytes, str]]:
        """Returns [(slot, filename, bytes, mime)]. Dates are relative to `today` so
        the 'bank proof within 180 days' rule behaves the same whenever it is run."""
        today = today or date.today()
        p = dict(self.profile)
        p["bank_letter_date"] = today - timedelta(days=p.get("bank_letter_age_days", 9))
        out = []
        for spec in self.docs:
            pdf = RENDERERS[spec.render](p)
            stem = f"{self.key}_{spec.slot.lower()}"
            if spec.variant == "scan-pdf":
                out.append((spec.slot, f"{stem}_scanned.pdf", to_scanned(pdf, as_pdf=True), "application/pdf"))
            elif spec.variant == "scan-png":
                out.append((spec.slot, f"{stem}_scanned.png", to_scanned(pdf, as_pdf=False), "image/png"))
            else:
                out.append((spec.slot, f"{stem}.pdf", pdf, "application/pdf"))
        return out


ALL_DOCS = [DocSpec("COI", "COI"), DocSpec("GST_CERT", "GST_CERT"), DocSpec("BANK_PROOF", "BANK_PROOF")]

SCENARIOS: list[Scenario] = [
    Scenario(
        key="clean-vendor",
        title="Clean vendor",
        summary="Complete form, all three documents, consistent details. The bank letter is a scanned image, "
                "so it goes through OCR.",
        expected_status="APPROVED",
        demonstrates="Happy path, OCR on a scanned document, suffix-normalised name matching "
                     "(“Private Limited” vs “PVT LTD”).",
        profile=_profile(
            legal_name="Northwind Analytics Private Limited", trade_name="Northwind Analytics",
            cin="U72900KA2019PTC123456", pan="AAZCN4821K", state_code="29",
            address_line="No. 14, 2nd Floor, Lakeview Road, Koramangala", city="Bengaluru",
            state="Karnataka", pincode="560034",
            incorporation_date=date(2019, 3, 14), gst_registration_date=date(2019, 7, 1),
            contact_name="Ananya Rao", contact_email="accounts@northwind-analytics.example",
            contact_phone="+91 98450 12345",
            bank_name="Lotus Demo Bank", bank_branch="Koramangala", bank_ifsc_code="DEMO0004417",
            bank_account_number="50200044172093", bank_holder="NORTHWIND ANALYTICS PVT LTD",
        ),
        docs=[DocSpec("COI", "COI"), DocSpec("GST_CERT", "GST_CERT"),
              DocSpec("BANK_PROOF", "BANK_PROOF", variant="scan-pdf")],
    ),
    Scenario(
        key="missing-document",
        title="Missing GST certificate",
        summary="Everything is correct, but the vendor did not upload the GST registration certificate.",
        expected_status="PENDING",
        demonstrates="Completeness check, vendor follow-up request listing exactly what is missing.",
        profile=_profile(
            legal_name="Bluepeak Facility Services Private Limited",
            cin="U74999MH2017PTC298114", pan="AAQCB7310M", state_code="27",
            address_line="Unit 302, Riverside Business Bay, Baner Road", city="Pune",
            state="Maharashtra", pincode="411045",
            incorporation_date=date(2017, 8, 2), gst_registration_date=date(2017, 9, 12),
            contact_name="Rohan Kulkarni", contact_email="vendor.desk@bluepeak.example",
            contact_phone="+91 90110 44821",
            bank_name="Kestrel Demo Bank", bank_branch="Baner", bank_ifsc_code="KDBX0000912",
            bank_account_number="091220007731", bank_holder="BLUEPEAK FACILITY SERVICES PRIVATE LIMITED",
        ),
        docs=[DocSpec("COI", "COI"), DocSpec("BANK_PROOF", "BANK_PROOF")],
    ),
    Scenario(
        key="bank-name-mismatch",
        title="Bank account held by another party",
        summary="Form and registration documents say Saffron Freight Solutions, but the bank letter is for an "
                "account held by “Harbourline Traders”.",
        expected_status="PENDING",
        demonstrates="Cross-document consistency, conservative name matching, routing to manual review "
                     "rather than auto-approval or auto-rejection.",
        profile=_profile(
            legal_name="Saffron Freight Solutions Private Limited",
            cin="U63090TN2020PTC137402", pan="AAHCS2967Q", state_code="33",
            address_line="Plot 9, SIDCO Industrial Estate, Guindy", city="Chennai",
            state="Tamil Nadu", pincode="600032",
            incorporation_date=date(2020, 1, 20), gst_registration_date=date(2020, 2, 15),
            contact_name="Karthik Subramanian", contact_email="finance@saffronfreight.example",
            contact_phone="+91 94440 27316",
            bank_name="Lotus Demo Bank", bank_branch="Guindy", bank_ifsc_code="DEMO0002250",
            bank_account_number="50200071840266", bank_holder="HARBOURLINE TRADERS",
        ),
        docs=ALL_DOCS,
    ),
    Scenario(
        key="tax-identity-conflict",
        title="GST certificate of a different taxpayer",
        summary="The vendor's form GSTIN is valid, but the GST certificate uploaded carries a GSTIN that embeds a "
                "different PAN, so it belongs to another legal taxpayer.",
        expected_status="REJECTED",
        demonstrates="Identifier cross-check (GSTIN embeds PAN), explicit hard-failure policy with reason.",
        profile=_profile(
            legal_name="Kestrel Components Private Limited",
            cin="U29299GJ2016PTC091273", pan="AAKCK5502D", state_code="24",
            address_line="Shed 41, Phase II, Vatva GIDC", city="Ahmedabad",
            state="Gujarat", pincode="382445",
            incorporation_date=date(2016, 5, 9), gst_registration_date=date(2017, 7, 1),
            contact_name="Meera Shah", contact_email="ap@kestrelcomponents.example",
            contact_phone="+91 99250 61804",
            bank_name="Kestrel Demo Bank", bank_branch="Vatva", bank_ifsc_code="KDBX0000477",
            bank_account_number="047730009182", bank_holder="KESTREL COMPONENTS PRIVATE LIMITED",
            gst_gstin=gstin("24", "AAJCM9081P"),
        ),
        docs=ALL_DOCS,
    ),
    Scenario(
        key="shared-bank-account",
        title="Bank account already used by another vendor",
        summary="All documents are internally consistent, but the bank account is already registered to an "
                "existing, different vendor in the vendor master.",
        expected_status="REJECTED",
        demonstrates="Duplicate detection against the internal vendor master; why document consistency alone "
                     "is not enough (payment-redirection fraud).",
        profile=_profile(
            legal_name="Orbit Office Supplies Private Limited",
            cin="U52390DL2021PTC384520", pan="AAOCO6634H", state_code="07",
            address_line="B-118, Okhla Industrial Area Phase I", city="New Delhi",
            state="Delhi", pincode="110020",
            incorporation_date=date(2021, 6, 30), gst_registration_date=date(2021, 8, 3),
            contact_name="Vikram Malhotra", contact_email="billing@orbitoffice.example",
            contact_phone="+91 98111 30927",
            bank_name="Lotus Demo Bank", bank_branch="Okhla", bank_ifsc_code="DEMO0001830",
            bank_account_number="50200018300457",  # = vendor master V-1007 (Vantage Print Solutions)
            bank_holder="ORBIT OFFICE SUPPLIES PVT LTD",
        ),
        docs=ALL_DOCS,
    ),
]

SCENARIOS_BY_KEY = {s.key: s for s in SCENARIOS}
