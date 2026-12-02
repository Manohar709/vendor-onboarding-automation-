"""SQLAlchemy models. Portable across SQLite (dev/tests) and PostgreSQL."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Case(Base):
    """One onboarding submission and its automated outcome."""
    __tablename__ = "cases"

    id: Mapped[int] = mapped_column(primary_key=True)
    ref: Mapped[str | None] = mapped_column(String(20), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(20), index=True, default="PROCESSING")
    pending_owner: Mapped[str | None] = mapped_column(String(20))       # VENDOR | REVIEW
    decision_reason: Mapped[str | None] = mapped_column(Text)
    decision_codes: Mapped[list | None] = mapped_column(JSON)          # check codes that drove the decision
    policy_version: Mapped[str | None] = mapped_column(String(40))
    legal_name: Mapped[str] = mapped_column(String(200), index=True)
    gstin: Mapped[str | None] = mapped_column(String(20), index=True)
    form: Mapped[dict] = mapped_column(JSON)
    source: Mapped[str] = mapped_column(String(20), default="web-form")  # web-form | demo-scenario
    scenario_key: Mapped[str | None] = mapped_column(String(40))
    reviewer_summary: Mapped[str | None] = mapped_column(Text)
    follow_up: Mapped[dict | None] = mapped_column(JSON)               # {subject, body, items, generated_by}
    llm_used: Mapped[bool] = mapped_column(Boolean, default=False)
    review_state: Mapped[str] = mapped_column(String(20), default="NONE")  # NONE | REVIEWED
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    processing_ms: Mapped[int | None] = mapped_column(Integer)

    documents: Mapped[list["Document"]] = relationship(back_populates="case", order_by="Document.id")
    steps: Mapped[list["RunStep"]] = relationship(order_by="RunStep.seq")
    checks: Mapped[list["Check"]] = relationship(order_by="Check.seq")
    fields: Mapped[list["ExtractedField"]] = relationship(order_by="ExtractedField.id")
    audit: Mapped[list["AuditEvent"]] = relationship(order_by="AuditEvent.id")
    reviews: Mapped[list["Review"]] = relationship(order_by="Review.id")


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id"), index=True)
    slot: Mapped[str] = mapped_column(String(20))                  # what the vendor uploaded it as
    original_filename: Mapped[str] = mapped_column(String(255))
    stored_path: Mapped[str | None] = mapped_column(String(500))  # None if the file was refused
    mime: Mapped[str | None] = mapped_column(String(60))
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    sha256: Mapped[str | None] = mapped_column(String(64))
    upload_error: Mapped[str | None] = mapped_column(Text)         # refused at intake (type/size)
    detected_type: Mapped[str | None] = mapped_column(String(20))
    classification_scores: Mapped[dict | None] = mapped_column(JSON)
    extraction_method: Mapped[str | None] = mapped_column(String(20))  # text-layer | ocr | mixed
    ocr_confidence: Mapped[float | None] = mapped_column(Float)
    text_chars: Mapped[int | None] = mapped_column(Integer)
    pages: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="RECEIVED")  # RECEIVED|PROCESSED|UNREADABLE|INVALID
    error: Mapped[str | None] = mapped_column(Text)

    case: Mapped[Case] = relationship(back_populates="documents")


class ExtractedField(Base):
    __tablename__ = "extracted_fields"

    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id"), index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"))
    field: Mapped[str] = mapped_column(String(40))
    value: Mapped[str] = mapped_column(Text)
    confidence: Mapped[float] = mapped_column(Float)
    method: Mapped[str] = mapped_column(String(20))
    page: Mapped[int] = mapped_column(Integer, default=1)
    snippet: Mapped[str | None] = mapped_column(Text)


class Check(Base):
    __tablename__ = "checks"

    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    stage: Mapped[str] = mapped_column(String(30))
    code: Mapped[str] = mapped_column(String(40), index=True)
    category: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(200))
    result: Mapped[str] = mapped_column(String(10))       # PASS | WARN | FAIL | SKIP
    outcome: Mapped[str] = mapped_column(String(20))      # effect when FAIL: PENDING_VENDOR|PENDING_REVIEW|REJECT|NONE
    message: Mapped[str] = mapped_column(Text)
    details: Mapped[dict | None] = mapped_column(JSON)     # compared values (already masked)


class RunStep(Base):
    __tablename__ = "run_steps"

    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    key: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(12), default="QUEUED")  # QUEUED|RUNNING|PASSED|WARNING|FAILED|ERROR
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    summary: Mapped[str | None] = mapped_column(Text)
    output: Mapped[dict | None] = mapped_column(JSON)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    actor: Mapped[str] = mapped_column(String(80))       # "system" or reviewer name
    event: Mapped[str] = mapped_column(String(60))
    details: Mapped[dict | None] = mapped_column(JSON)


class Review(Base):
    """Human review is recorded alongside — never on top of — the automated decision."""
    __tablename__ = "reviews"

    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id"), index=True)
    reviewer: Mapped[str] = mapped_column(String(80))
    action: Mapped[str] = mapped_column(String(30))  # REVIEWED_OK | REQUEST_INFO | ESCALATE | NOTE
    note: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class VendorMaster(Base):
    """Existing approved vendors (synthetic). Used for duplicate detection."""
    __tablename__ = "vendor_master"

    id: Mapped[int] = mapped_column(primary_key=True)
    vendor_code: Mapped[str] = mapped_column(String(20), unique=True)
    legal_name: Mapped[str] = mapped_column(String(200))
    gstin: Mapped[str] = mapped_column(String(20), index=True)
    pan: Mapped[str] = mapped_column(String(10), index=True)
    bank_account: Mapped[str] = mapped_column(String(20), index=True)
    bank_ifsc: Mapped[str] = mapped_column(String(11))
    city: Mapped[str] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE")
    onboarded_on: Mapped[str] = mapped_column(String(10))
