"""Submission service — the single entry point used by BOTH the web form and the
demo-scenario loader, so demo runs exercise exactly the same code path."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.models import AuditEvent, Case, Document
from app.pipeline.runner import create_steps
from app.rules import policy as P
from app.rules.validators import clean_id
from app.storage import safe_display_name, store_upload


class SubmissionForm(BaseModel):
    """Backend input validation: types and lengths. Business completeness is a pipeline check
    (a missing field leads to PENDING with a follow-up, not to an HTTP error)."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore")

    legal_name: str = Field("", max_length=200)
    trade_name: str = Field("", max_length=200)
    cin: str = Field("", max_length=30)
    pan: str = Field("", max_length=15)
    gstin: str = Field("", max_length=20)
    address_line: str = Field("", max_length=300)
    city: str = Field("", max_length=80)
    state: str = Field("", max_length=60)
    pincode: str = Field("", max_length=10)
    contact_name: str = Field("", max_length=120)
    contact_email: str = Field("", max_length=200)
    contact_phone: str = Field("", max_length=30)
    bank_account_holder: str = Field("", max_length=200)
    bank_account_number: str = Field("", max_length=30)
    bank_ifsc: str = Field("", max_length=15)
    bank_name: str = Field("", max_length=120)


def create_case(db: Session, form: SubmissionForm, files: list[tuple[str, str, bytes]],
                source: str = "web-form", scenario_key: str | None = None) -> Case:
    """files: [(slot, original filename, bytes)]. Unknown slots are ignored."""
    data = form.model_dump()
    case = Case(legal_name=data["legal_name"] or "(legal name not provided)", gstin=clean_id(data["gstin"]) or None,
                form=data, source=source, scenario_key=scenario_key, status=P.STATUS_PROCESSING)
    db.add(case)
    db.flush()
    case.ref = f"VG-{case.id:05d}"
    for slot, filename, blob in files:
        if slot not in P.DOC_TYPES:
            continue
        stored = store_upload(case.id, slot, filename, blob)
        db.add(Document(case_id=case.id, slot=slot, original_filename=safe_display_name(filename),
                        stored_path=stored.stored_path, mime=stored.mime, size_bytes=stored.size,
                        sha256=stored.sha256, upload_error=stored.error,
                        status="INVALID" if stored.error else "RECEIVED"))
    create_steps(db, case.id)
    db.add(AuditEvent(case_id=case.id, actor="system" if source == "demo-scenario" else "vendor",
                      event="case.submitted", details={"source": source, "scenario": scenario_key,
                                                       "documents": [f[0] for f in files]}))
    db.commit()
    db.refresh(case)
    return case
