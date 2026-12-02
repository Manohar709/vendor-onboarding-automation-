"""Turns ORM objects into API payloads. ALL masking of sensitive identifiers
happens here, so nothing unmasked leaves the backend."""
from __future__ import annotations

from datetime import timezone

from app.models import Case
from app.rules import policy as P
from app.rules.validators import mask_field

SENSITIVE_FORM = {"bank_account_number": "account_number", "pan": "pan", "gstin": "gstin"}
SENSITIVE_DOC_FIELDS = {"account_number": "account_number", "pan": "pan", "gstin": "gstin"}


def iso(dt):
    """Always emit an explicit UTC offset. SQLite returns naive datetimes (stored as UTC);
    without the offset browsers would parse them as local time."""
    if not dt:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def case_summary(c: Case) -> dict:
    return {
        "id": c.id, "ref": c.ref, "legal_name": c.legal_name, "status": c.status,
        "pending_owner": c.pending_owner, "decision_reason": c.decision_reason, "source": c.source,
        "scenario_key": c.scenario_key, "created_at": iso(c.created_at), "completed_at": iso(c.completed_at),
        "processing_ms": c.processing_ms, "review_state": c.review_state,
        "city": (c.form or {}).get("city"), "state": (c.form or {}).get("state"),
    }


def step_dict(s) -> dict:
    return {"seq": s.seq, "key": s.key, "name": s.name, "status": s.status, "started_at": iso(s.started_at),
            "finished_at": iso(s.finished_at), "duration_ms": s.duration_ms, "summary": s.summary,
            "output": s.output}


def check_dict(c) -> dict:
    d = P.CHECKS.get(c.code)
    return {"id": c.id, "seq": c.seq, "stage": c.stage, "code": c.code, "category": c.category, "title": c.title,
            "result": c.result, "outcome": c.outcome, "message": c.message, "details": c.details,
            "rationale": d.rationale if d else None}


def _cell(fields_by_slot, slot, name, mask_as=None):
    fv = fields_by_slot.get(slot, {}).get(name)
    if not fv:
        return None
    return {"value": mask_field(mask_as, fv.value) if mask_as else fv.value, "confidence": fv.confidence,
            "method": fv.method, "page": fv.page}


def comparison_rows(c: Case) -> list[dict]:
    docs = {d.id: d for d in c.documents}
    by_slot: dict[str, dict] = {}
    for f in c.fields:
        d = docs.get(f.document_id)
        if d and d.detected_type == d.slot:
            by_slot.setdefault(d.slot, {})[f.field] = f
    form = c.form or {}
    checks = {}
    for ch in c.checks:
        checks.setdefault(ch.code, []).append(ch)

    def status(codes):
        results = [x.result for code in codes for x in checks.get(code, [])]
        for r in ("FAIL", "WARN", "PASS"):
            if r in results:
                return r
        return "SKIP"

    addr = ", ".join(x for x in [form.get("address_line"), form.get("city"), form.get("state"), form.get("pincode")] if x)
    rows = [
        ("Legal name", form.get("legal_name"), _cell(by_slot, "COI", "company_name"),
         _cell(by_slot, "GST_CERT", "legal_name"), _cell(by_slot, "BANK_PROOF", "account_holder"),
         ["NAME_COI", "NAME_GST", "NAME_BANK"]),
        ("GSTIN", mask_field("gstin", form.get("gstin")), None, _cell(by_slot, "GST_CERT", "gstin", "gstin"), None,
         ["GSTIN_DOC", "GST_CERT_TAXPAYER"]),
        ("PAN", mask_field("pan", form.get("pan")), _cell(by_slot, "COI", "pan", "pan"), None, None, ["PAN_DOC"]),
        ("CIN", form.get("cin"), _cell(by_slot, "COI", "cin"), None, None, ["CIN_DOC"]),
        ("Bank account", mask_field("account_number", form.get("bank_account_number")), None, None,
         _cell(by_slot, "BANK_PROOF", "account_number", "account_number"), ["ACCOUNT_DOC"]),
        ("IFSC", form.get("bank_ifsc"), None, None, _cell(by_slot, "BANK_PROOF", "ifsc"), ["IFSC_DOC"]),
        ("Address", addr, _cell(by_slot, "COI", "registered_address"), _cell(by_slot, "GST_CERT", "principal_address"),
         None, ["ADDRESS_GST"]),
    ]
    return [{"field": label, "form": fv, "COI": coi, "GST_CERT": gst, "BANK_PROOF": bank, "status": status(codes),
             "checks": codes} for label, fv, coi, gst, bank, codes in rows]


def case_detail(c: Case) -> dict:
    form = dict(c.form or {})
    for k, mk in SENSITIVE_FORM.items():
        form[k] = mask_field(mk, form.get(k))
    docs = {d.id: d for d in c.documents}
    return {
        **case_summary(c),
        "decision_codes": c.decision_codes or [],
        "policy_version": c.policy_version,
        "llm_used": c.llm_used,
        "form": form,
        "documents": [{
            "id": d.id, "slot": d.slot, "slot_label": P.DOC_TYPES.get(d.slot, d.slot),
            "original_filename": d.original_filename, "mime": d.mime, "size_bytes": d.size_bytes,
            "status": d.status, "detected_type": d.detected_type, "extraction_method": d.extraction_method,
            "ocr_confidence": d.ocr_confidence, "text_chars": d.text_chars, "pages": d.pages,
            "upload_error": d.upload_error, "error": d.error, "has_file": bool(d.stored_path),
            "sha256": d.sha256[:12] if d.sha256 else None,
        } for d in c.documents],
        "fields": [{
            "document_id": f.document_id, "slot": docs[f.document_id].slot if f.document_id in docs else None,
            "field": f.field,
            "value": mask_field(SENSITIVE_DOC_FIELDS[f.field], f.value) if f.field in SENSITIVE_DOC_FIELDS else f.value,
            "confidence": f.confidence, "method": f.method, "page": f.page,
            # snippets around sensitive values would leak them — omit
            "snippet": None if f.field in SENSITIVE_DOC_FIELDS else f.snippet,
        } for f in c.fields],
        "checks": [check_dict(x) for x in c.checks],
        "steps": [step_dict(s) for s in c.steps],
        "comparison": comparison_rows(c),
        "reviewer_summary": c.reviewer_summary,
        "follow_up": c.follow_up,
        "audit": [{"id": a.id, "at": iso(a.at), "actor": a.actor, "event": a.event, "details": a.details} for a in c.audit],
        "reviews": [{"id": r.id, "reviewer": r.reviewer, "action": r.action, "note": r.note,
                     "created_at": iso(r.created_at)} for r in c.reviews],
    }
