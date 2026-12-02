"""VendorGate API."""
from __future__ import annotations

import json
import logging
import threading
import time
from collections import Counter
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from typing import Literal

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app import serializers as S
from app.config import settings
from app.db import SessionLocal, get_db, init_db
from app.demo.scenarios import SCENARIOS, SCENARIOS_BY_KEY
from app.models import AuditEvent, Case, Check, Document, Review, VendorMaster
from app.pipeline.runner import recover_interrupted, run_case
from app.rules import policy as P
from app.rules.validators import mask_field
from app.services import SubmissionForm, create_case
from app.storage import read_stored

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("vendorgate")


def _warm_ocr():
    try:
        from app.pipeline.extraction import _engine
        _engine()
        log.info("OCR engine ready")
    except Exception:
        log.exception("OCR engine failed to load — scanned documents will be marked unreadable")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    n = recover_interrupted()
    if n:
        log.warning("Recovered %d case(s) interrupted by a previous shutdown -> pending manual review", n)
    threading.Thread(target=_warm_ocr, daemon=True).start()  # avoid a slow first OCR during the demo
    yield


app = FastAPI(title="VendorGate API", version="1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"])

SLOT_PARAMS = {"COI": "coi", "GST_CERT": "gst_cert", "BANK_PROOF": "bank_proof"}


# ------------------------------------------------------------------ meta
@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": settings.database_url.split(":", 1)[0],
            "llm": "gemini" if settings.llm_enabled else "not configured (template fallback)",
            "llm_extraction_assist": settings.llm_enabled and settings.llm_extraction_assist,
            "ocr": "rapidocr-onnxruntime", "policy_version": P.POLICY_VERSION}


@app.get("/api/policy")
def policy():
    return {
        "version": P.POLICY_VERSION,
        "required_documents": [{"type": t, "label": P.DOC_TYPES[t]} for t in P.REQUIRED_DOCS],
        "required_fields": P.REQUIRED_FORM_FIELDS,
        "thresholds": {"name_similar": P.NAME_SIMILAR_THRESHOLD, "min_ocr_confidence": P.MIN_OCR_CONFIDENCE,
                       "bank_proof_max_age_days": P.BANK_PROOF_MAX_AGE_DAYS, "max_upload_mb": settings.max_upload_mb},
        "checks": [{"code": k, "title": v.title, "category": v.category, "on_fail": v.on_fail, "rationale": v.rationale}
                   for k, v in P.CHECKS.items()],
        "decision_rules": [
            "R1 any failed check with outcome REJECT → REJECTED",
            "R2 any failed check with outcome PENDING_VENDOR → PENDING (awaiting vendor)",
            "R3 any failed check with outcome PENDING_REVIEW → PENDING (manual review)",
            "R4 otherwise → APPROVED",
        ],
    }


# ------------------------------------------------------------------ submissions
@app.post("/api/cases", status_code=201)
async def submit_case(
    background: BackgroundTasks,
    data: str = Form(..., description="JSON object with the vendor form fields"),
    coi: UploadFile | None = File(None),
    gst_cert: UploadFile | None = File(None),
    bank_proof: UploadFile | None = File(None),
    db: Session = Depends(get_db),
):
    try:
        form = SubmissionForm(**json.loads(data))
    except (ValueError, ValidationError) as exc:
        raise HTTPException(422, f"Invalid form data: {exc}") from exc
    max_bytes = int(settings.max_upload_mb * 1024 * 1024)
    files = []
    for slot, up in (("COI", coi), ("GST_CERT", gst_cert), ("BANK_PROOF", bank_proof)):
        if up is None or not up.filename:
            continue
        blob = await up.read(max_bytes + 1)  # never read unbounded input into memory
        files.append((slot, up.filename, blob))
    case = create_case(db, form, files)
    background.add_task(run_case, case.id)
    return {"id": case.id, "ref": case.ref}


@app.get("/api/scenarios")
def list_scenarios():
    return [{"key": s.key, "title": s.title, "summary": s.summary, "expected_status": s.expected_status,
             "demonstrates": s.demonstrates, "documents": [d.slot for d in s.docs],
             "scanned": [d.slot for d in s.docs if d.variant != "pdf"]} for s in SCENARIOS]


def _scenario(key: str):
    s = SCENARIOS_BY_KEY.get(key)
    if not s:
        raise HTTPException(404, "Unknown scenario")
    return s


@app.get("/api/scenarios/{key}/form")
def scenario_form(key: str):
    """Prefill data for the submission form (the user then submits it like any vendor)."""
    return _scenario(key).form()


@app.get("/api/scenarios/{key}/documents/{slot}")
def scenario_document(key: str, slot: str):
    """The generated synthetic file, so it can be uploaded through the normal form."""
    for s_slot, name, blob, mime in _scenario(key).build_files():
        if s_slot == slot:
            return Response(blob, media_type=mime, headers={"Content-Disposition": f'attachment; filename="{name}"'})
    raise HTTPException(404, "This scenario has no document for that slot")


@app.post("/api/scenarios/{key}/run", status_code=201)
def run_scenario(key: str, background: BackgroundTasks, db: Session = Depends(get_db)):
    """One-click demo: generates the scenario's documents and submits them through the SAME service."""
    s = _scenario(key)
    files = [(slot, name, blob) for slot, name, blob, _ in s.build_files()]
    case = create_case(db, SubmissionForm(**s.form()), files, source="demo-scenario", scenario_key=key)
    background.add_task(run_case, case.id)
    return {"id": case.id, "ref": case.ref}


# ------------------------------------------------------------------ cases
@app.get("/api/cases")
def list_cases(status: str | None = None, q: str | None = Query(None, max_length=100),
               limit: int = Query(100, le=500), db: Session = Depends(get_db)):
    stmt = select(Case).order_by(Case.id.desc()).limit(limit)
    if status:
        if status in ("PENDING_VENDOR", "PENDING_REVIEW"):
            stmt = stmt.where(Case.status == "PENDING", Case.pending_owner == status.split("_")[1])
        else:
            stmt = stmt.where(Case.status == status)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Case.legal_name.ilike(like), Case.ref.ilike(like)))
    return [S.case_summary(c) for c in db.scalars(stmt)]


def _get_case(db: Session, case_id: int) -> Case:
    c = db.get(Case, case_id)
    if not c:
        raise HTTPException(404, "Case not found")
    return c


@app.get("/api/cases/{case_id}")
def get_case(case_id: int, db: Session = Depends(get_db)):
    return S.case_detail(_get_case(db, case_id))


@app.get("/api/cases/{case_id}/stream")
def stream_case(case_id: int):
    """Server-Sent Events: pushes the case's stage progress until processing finishes."""
    with SessionLocal() as db:
        _get_case(db, case_id)

    def events():
        last, idle = None, 0
        while True:
            with SessionLocal() as db:
                c = db.get(Case, case_id)
                payload = {"status": c.status, "pending_owner": c.pending_owner, "decision_reason": c.decision_reason,
                           "steps": [S.step_dict(s) for s in c.steps],
                           "checks": [S.check_dict(x) for x in c.checks]}
            body = json.dumps(payload)
            if body != last:
                yield f"event: progress\ndata: {body}\n\n"
                last, idle = body, 0
            else:
                idle += 1
                if idle % 25 == 0:
                    yield ": keep-alive\n\n"
            if payload["status"] != P.STATUS_PROCESSING:
                yield "event: done\ndata: {}\n\n"
                return
            time.sleep(0.3)

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/documents/{doc_id}/file")
def document_file(doc_id: int, db: Session = Depends(get_db)):
    d = db.get(Document, doc_id)
    if not d or not d.stored_path:
        raise HTTPException(404, "File not available")
    return Response(read_stored(d.stored_path), media_type=d.mime or "application/octet-stream",
                    headers={"Content-Disposition": f'inline; filename="{d.original_filename}"',
                             "X-Content-Type-Options": "nosniff",
                             "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; img-src 'self'"})


class ReviewIn(BaseModel):
    reviewer: str = Field(..., min_length=2, max_length=80)
    action: Literal["REVIEWED_OK", "REQUEST_INFO", "ESCALATE", "NOTE"]
    note: str = Field(..., min_length=3, max_length=2000)


@app.post("/api/cases/{case_id}/reviews", status_code=201)
def add_review(case_id: int, body: ReviewIn, db: Session = Depends(get_db)):
    c = _get_case(db, case_id)
    if c.status == P.STATUS_PROCESSING:
        raise HTTPException(409, "Case is still processing")
    db.add(Review(case_id=c.id, reviewer=body.reviewer.strip(), action=body.action, note=body.note.strip()))
    if body.action != "NOTE":
        c.review_state = "REVIEWED"
    # The automated decision (status, reason, checks) is intentionally left untouched.
    db.add(AuditEvent(case_id=c.id, actor=body.reviewer.strip(), event="review.recorded",
                      details={"action": body.action, "automated_status_unchanged": c.status}))
    db.commit()
    db.refresh(c)
    return S.case_detail(c)


# ------------------------------------------------------------------ dashboard
@app.get("/api/stats")
def stats(db: Session = Depends(get_db)):
    rows = db.execute(select(Case.status, Case.pending_owner, func.count()).group_by(Case.status, Case.pending_owner)).all()
    counts = Counter()
    for status, owner, n in rows:
        counts[status] += n
        if status == "PENDING":
            counts[f"PENDING_{owner or 'REVIEW'}"] += n
    total = sum(n for s, _, n in rows)
    avg_ms = db.scalar(select(func.avg(Case.processing_ms)).where(Case.processing_ms.is_not(None)))
    top = db.execute(select(Check.code, Check.title, func.count()).where(Check.result == "FAIL")
                     .group_by(Check.code, Check.title).order_by(func.count().desc()).limit(6)).all()
    recent = db.scalars(select(Case).order_by(Case.id.desc()).limit(8)).all()
    activity = db.execute(
        select(AuditEvent, Case.ref, Case.legal_name).join(Case, Case.id == AuditEvent.case_id)
        .where(AuditEvent.event.in_(["case.submitted", "decision.recorded", "review.recorded"]))
        .order_by(AuditEvent.id.desc()).limit(12)).all()
    day_start = datetime.combine(date.today(), datetime.min.time()).astimezone(timezone.utc)
    return {
        "total": total,
        "approved": counts["APPROVED"], "pending": counts["PENDING"], "rejected": counts["REJECTED"],
        "processing": counts["PROCESSING"], "pending_vendor": counts["PENDING_VENDOR"],
        "pending_review": counts["PENDING_REVIEW"],
        "avg_processing_ms": int(avg_ms) if avg_ms else None,
        "today": db.scalar(select(func.count()).select_from(Case).where(Case.created_at >= day_start)) or 0,
        "top_issues": [{"code": c, "title": t, "count": n} for c, t, n in top],
        "recent_cases": [S.case_summary(c) for c in recent],
        "activity": [{"at": S.iso(a.at), "actor": a.actor, "event": a.event, "details": a.details,
                      "case_id": a.case_id, "ref": ref, "legal_name": name} for a, ref, name in activity],
        "vendor_master_size": db.scalar(select(func.count()).select_from(VendorMaster)),
    }


@app.get("/api/vendors")
def vendors(db: Session = Depends(get_db)):
    return [{"vendor_code": v.vendor_code, "legal_name": v.legal_name, "gstin": mask_field("gstin", v.gstin),
             "bank_account": mask_field("account_number", v.bank_account), "bank_ifsc": v.bank_ifsc,
             "city": v.city, "status": v.status, "onboarded_on": v.onboarded_on}
            for v in db.scalars(select(VendorMaster).order_by(VendorMaster.vendor_code))]
