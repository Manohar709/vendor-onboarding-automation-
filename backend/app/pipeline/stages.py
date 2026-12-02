"""The nine pipeline stages. Each stage records CheckResults on the context and
returns (summary, output) for the live run view. Stages never decide the final
status — that is done only by app/pipeline/decision.py from the checks.
"""
from __future__ import annotations

import re
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import llm
from app.config import settings
from app.models import Case, ExtractedField, VendorMaster
from app.pipeline.context import PipelineContext
from app.pipeline.extraction import DocumentUnreadable, extract_text
from app.pipeline.parsers import FieldValue, classify, compact, iso_to_date, parse_fields
from app.rules import policy as P
from app.rules import validators as V
from app.rules.normalize import compare_addresses, compare_names
from app.storage import read_stored

DOC_SHORT = {"COI": "Incorporation certificate", "GST_CERT": "GST certificate", "BANK_PROOF": "Bank proof"}
DOC_PHRASE = {"COI": "incorporation certificate", "GST_CERT": "GST certificate", "BANK_PROOF": "bank proof"}


def _src(ctx: PipelineContext, doc_type: str, field: str) -> str:
    fv = ctx.fields.get(doc_type, {}).get(field)
    if not fv:
        return DOC_SHORT[doc_type]
    return f"{DOC_SHORT[doc_type]} ({fv.method}, p.{fv.page})"


# ---------------------------------------------------------------- 1. intake
def stage_intake(ctx: PipelineContext, db: Session):
    missing = [label for key, label in P.REQUIRED_FORM_FIELDS.items() if not str(ctx.form.get(key) or "").strip()]
    if missing:
        ctx.check("FORM_REQUIRED_FIELDS", P.FAIL, f"{len(missing)} required field(s) missing: {', '.join(missing)}",
                  {"missing": missing})
    else:
        ctx.check("FORM_REQUIRED_FIELDS", P.PASS, f"All {len(P.REQUIRED_FORM_FIELDS)} required form fields provided")
    docs = list(ctx.documents.values())
    return (f"Case {ctx.case.ref} created for “{ctx.case.legal_name}” with {len(docs)} document(s)",
            {"case_ref": ctx.case.ref, "source": ctx.case.source, "documents": [d.slot for d in docs],
             "form_fields_filled": sum(1 for v in ctx.form.values() if str(v or "").strip())})


# ---------------------------------------------------------------- 2. document checks
def stage_document_checks(ctx: PipelineContext, db: Session):
    for slot in P.REQUIRED_DOCS:
        doc = ctx.documents.get(slot)
        if doc is None:
            ctx.check("DOC_REQUIRED", P.FAIL, f"{P.DOC_TYPES[slot]} was not uploaded", {"doc_type": slot})
        else:
            ctx.check("DOC_REQUIRED", P.PASS, f"{P.DOC_TYPES[slot]} uploaded", {"doc_type": slot})
    for slot, doc in ctx.documents.items():
        if doc.upload_error:
            doc.status = "INVALID"
            ctx.check("DOC_FILE_VALID", P.FAIL, f"{DOC_SHORT.get(slot, slot)}: {doc.upload_error}",
                      {"doc_type": slot, "filename": doc.original_filename})
        else:
            ctx.check("DOC_FILE_VALID", P.PASS,
                      f"{DOC_SHORT.get(slot, slot)}: {doc.mime}, {doc.size_bytes / 1024:.0f} KB, checksum recorded",
                      {"doc_type": slot, "filename": doc.original_filename})
    present = [s for s in P.REQUIRED_DOCS if s in ctx.documents and not ctx.documents[s].upload_error]
    return (f"{len(present)} of {len(P.REQUIRED_DOCS)} required documents present and valid",
            {"required": P.REQUIRED_DOCS, "valid": present})


# ---------------------------------------------------------------- 3. extraction / OCR
def _llm_fill(doc_type: str, text: str, missing: list[str]) -> dict[str, FieldValue]:
    """Ask the LLM only for fields deterministic parsing could not find, then keep a value
    ONLY if it literally appears in the document text (prevents hallucinated values)."""
    prompt = (
        f"You extract fields from an Indian vendor onboarding document of type {doc_type}.\n"
        f"Return a JSON object with exactly these keys: {missing}.\n"
        "Copy each value verbatim from the text. If a value is not explicitly present, use null. "
        "Never infer or invent values. Dates as DD/MM/YYYY.\n\nDOCUMENT TEXT:\n" + text[:6000]
    )
    data = llm.generate_json(prompt, temperature=0.0) or {}
    out: dict[str, FieldValue] = {}
    haystack = compact(text)
    for f in missing:
        val = data.get(f)
        if isinstance(val, str) and val.strip() and compact(val) and compact(val) in haystack:
            out[f] = FieldValue(f, val.strip().upper(), 0.6, "llm-assisted", 1, "value located in text by LLM")
    return out


def stage_extraction(ctx: PipelineContext, db: Session):
    summary_rows = []
    for slot, doc in ctx.documents.items():
        if doc.upload_error or not doc.stored_path:
            continue
        name = DOC_SHORT.get(slot, slot)
        try:
            ext = extract_text(read_stored(doc.stored_path), doc.mime or "")
        except DocumentUnreadable as exc:
            doc.status, doc.error = "UNREADABLE", str(exc)
            ctx.check("DOC_READABLE", P.FAIL, f"{name}: {exc}", {"doc_type": slot})
            summary_rows.append({"slot": slot, "status": "unreadable"})
            continue
        doc.extraction_method, doc.text_chars, doc.pages = ext.method, ext.char_count, len(ext.pages)
        doc.ocr_confidence = ext.confidence if ext.method != "text-layer" else None
        if ext.char_count < P.MIN_TEXT_CHARS:
            doc.status = "UNREADABLE"
            ctx.check("DOC_READABLE", P.FAIL,
                      f"{name}: only {ext.char_count} characters could be read — blank page or illegible scan",
                      {"doc_type": slot, "method": ext.method})
            summary_rows.append({"slot": slot, "status": "unreadable", "method": ext.method})
            continue
        ctx.check("DOC_READABLE", P.PASS, f"{name}: {ext.char_count} characters read via {ext.method}",
                  {"doc_type": slot, "method": ext.method})
        if ext.method != "text-layer":
            ok = ext.confidence >= P.MIN_OCR_CONFIDENCE
            ctx.check("OCR_CONFIDENCE", P.PASS if ok else P.FAIL,
                      f"{name}: mean OCR confidence {ext.confidence:.0%} (threshold {P.MIN_OCR_CONFIDENCE:.0%})",
                      {"doc_type": slot, "confidence": ext.confidence})

        detected, scores = classify(ext.text)
        doc.detected_type, doc.classification_scores = detected, scores
        if detected != slot:
            what = P.DOC_TYPES.get(detected, "an unrecognised document")
            ctx.check("DOC_TYPE_MATCH", P.FAIL, f"File uploaded as {P.DOC_TYPES[slot]} looks like {what}",
                      {"doc_type": slot, "detected": detected, "scores": scores})
        else:
            ctx.check("DOC_TYPE_MATCH", P.PASS, f"{name}: content matches the upload slot", {"doc_type": slot})

        parse_as = detected if detected in P.DOC_FIELDS else slot
        fields = parse_fields(parse_as, ext)
        missing_key = [f for f in P.KEY_FIELDS.get(parse_as, []) if f not in fields]
        if missing_key and settings.llm_enabled and settings.llm_extraction_assist:
            filled = _llm_fill(parse_as, ext.text, missing_key)
            if filled:
                ctx.llm_used = True
                fields.update(filled)
                missing_key = [f for f in missing_key if f not in fields]
        for fv in fields.values():
            db.add(ExtractedField(case_id=ctx.case.id, document_id=doc.id, field=fv.field,
                                  value=fv.value, confidence=fv.confidence, method=fv.method,
                                  page=fv.page, snippet=fv.snippet[:300]))
        if detected == slot:  # only trust fields from a document in the right slot
            ctx.fields[slot] = fields
            ctx.texts[slot] = ext.text
            if missing_key:
                ctx.check("DOC_KEY_FIELDS", P.FAIL, f"{name}: could not confidently locate {', '.join(missing_key)}",
                          {"doc_type": slot, "missing": missing_key})
            else:
                ctx.check("DOC_KEY_FIELDS", P.PASS, f"{name}: {len(fields)} fields extracted", {"doc_type": slot})
        doc.status = "PROCESSED"
        summary_rows.append({"slot": slot, "detected": detected, "method": ext.method,
                             "confidence": ext.confidence, "fields": len(fields)})
    n_ocr = sum(1 for r in summary_rows if r.get("method") == "ocr")
    n_fields = sum(r.get("fields", 0) for r in summary_rows)
    return (f"{len(summary_rows)} document(s) read ({n_ocr} via OCR), {n_fields} fields extracted",
            {"documents": summary_rows})


# ---------------------------------------------------------------- 4. field validation
def stage_field_validation(ctx: PipelineContext, db: Session):
    f = ctx.form
    fmt_checks = [
        ("GSTIN_FORMAT", "gstin", V.validate_gstin),
        ("PAN_FORMAT", "pan", V.validate_pan),
        ("CIN_FORMAT", "cin", V.validate_cin),
        ("IFSC_FORMAT", "bank_ifsc", V.validate_ifsc),
        ("ACCOUNT_FORMAT", "bank_account_number", V.validate_account_number),
        ("PIN_FORMAT", "pincode", V.validate_pin),
        ("CONTACT_EMAIL", "contact_email", V.validate_email),
        ("CONTACT_PHONE", "contact_phone", V.validate_phone),
    ]
    valid: dict[str, bool] = {}
    for code, key, fn in fmt_checks:
        if not str(f.get(key) or "").strip():
            ctx.check(code, P.SKIP, "Not checked — field missing (see required fields)")
            valid[key] = False
            continue
        ok, msg = fn(f.get(key))
        valid[key] = ok
        ctx.check(code, P.PASS if ok else P.FAIL, msg,
                  {"field": key, "value": V.mask_field(_mask_key(key), f.get(key))})

    gstin, pan = V.clean_id(f.get("gstin")), V.clean_id(f.get("pan"))
    if valid.get("gstin") and valid.get("pan"):
        ok = gstin[2:12] == pan
        ctx.check("GSTIN_PAN_LINK", P.PASS if ok else P.FAIL,
                  "PAN embedded in the GSTIN matches the company PAN" if ok else
                  "The GSTIN entered contains a different PAN from the company PAN entered",
                  {"gstin_pan": V.mask(gstin[2:12]), "pan": V.mask(pan)})
        state_code = V.STATE_NAME_TO_GST.get(str(f.get("state") or "").strip().upper())
        if state_code:
            ok = gstin[:2] == state_code
            ctx.check("GSTIN_STATE", P.PASS if ok else P.FAIL,
                      f"GSTIN state code {gstin[:2]} ({V.STATES[gstin[:2]][0]}) "
                      + ("matches" if ok else f"differs from the registered state {f.get('state')} ({state_code})"))
        else:
            ctx.check("GSTIN_STATE", P.SKIP, f"State '{f.get('state')}' not in the supported state list")
    else:
        ctx.check("GSTIN_PAN_LINK", P.SKIP, "Not checked — GSTIN or PAN format invalid")
        ctx.check("GSTIN_STATE", P.SKIP, "Not checked — GSTIN format invalid")

    if valid.get("pan"):
        core = re.sub(r"^(M/S\.?|THE)\s+", "", str(f.get("legal_name") or "").upper().strip())
        if core:
            ok = core[0] == pan[4]
            ctx.check("PAN_NAME_INITIAL", P.PASS if ok else P.WARN,
                      f"PAN 5th character '{pan[4]}' " + ("matches" if ok else "does not match")
                      + f" the first letter of the legal name '{core[0]}'" + ("" if ok else " (weak signal only)"))

    letter_date = iso_to_date(ctx.doc_field("BANK_PROOF", "letter_date"))
    if letter_date:
        age = (date.today() - letter_date).days
        if age < 0:
            ctx.check("BANK_PROOF_RECENT", P.FAIL, f"Bank proof is dated in the future ({letter_date.isoformat()})",
                      {"letter_date": letter_date.isoformat()})
        else:
            ok = age <= P.BANK_PROOF_MAX_AGE_DAYS
            ctx.check("BANK_PROOF_RECENT", P.PASS if ok else P.FAIL,
                      f"Bank proof issued {age} days ago (limit {P.BANK_PROOF_MAX_AGE_DAYS})",
                      {"letter_date": letter_date.isoformat(), "age_days": age})
    elif ctx.has_doc("BANK_PROOF"):
        ctx.check("BANK_PROOF_RECENT", P.SKIP, "No issue date on the bank proof (e.g. cancelled cheque) — rule not applicable")

    fails = sum(1 for c in ctx.checks if c.stage == ctx.current_stage and c.result == P.FAIL)
    return (f"Format checks complete — {fails} problem(s). Format validity is not registry verification.",
            {"note": "Checks format and checksums only; no government registry was queried."})


def _mask_key(form_key: str) -> str:
    return {"bank_account_number": "account_number", "pan": "pan", "gstin": "gstin"}.get(form_key, form_key)


# ---------------------------------------------------------------- 5. cross-document consistency
def _compare_ids(ctx, code, label, form_key, doc_type, doc_field, mask_key=None):
    form_v, doc_v = V.clean_id(ctx.form.get(form_key)), V.clean_id(ctx.doc_field(doc_type, doc_field))
    if not ctx.has_doc(doc_type):
        ctx.check(code, P.SKIP, f"Not compared — {DOC_PHRASE[doc_type]} not available")
        return None
    if not form_v or not doc_v:
        ctx.check(code, P.SKIP, f"Not compared — {label} missing on {'form' if not form_v else 'document'}")
        return None
    ok = form_v == doc_v
    mk = mask_key or form_key
    ctx.check(code, P.PASS if ok else P.FAIL,
              f"{label} on the form {'matches' if ok else 'does not match'} the {DOC_PHRASE[doc_type]}",
              {"compare": {"a_label": "Submission form", "a_value": V.mask_field(mk, form_v),
                           "b_label": _src(ctx, doc_type, doc_field), "b_value": V.mask_field(mk, doc_v),
                           "verdict": "MATCH" if ok else "DIFFERENT"}})
    return ok


def _compare_name(ctx, code, doc_type, doc_field, a_label="Legal name (form)"):
    if not ctx.has_doc(doc_type):
        ctx.check(code, P.SKIP, f"Not compared — {DOC_PHRASE[doc_type]} not available")
        return
    a, b = ctx.form.get("legal_name"), ctx.doc_field(doc_type, doc_field)
    if not b:
        ctx.check(code, P.SKIP, f"Not compared — name not found on {DOC_PHRASE[doc_type]}")
        return
    r = compare_names(a, b, P.NAME_SIMILAR_THRESHOLD)
    result = P.PASS if r.verdict == "MATCH" else P.FAIL
    what = {"NAME_BANK": "account holder", "NAME_COI": "company name", "NAME_GST": "legal name"}[code]
    if r.verdict == "MATCH":
        msg = f"The {what} on the {DOC_PHRASE[doc_type]} matches the legal name — {r.note.lower()}"
    else:
        rel = "different from" if r.verdict == "DIFFERENT" else "only similar to"
        msg = (f"The {what} on the {DOC_PHRASE[doc_type]} (“{b}”) is {rel} the legal name “{a}” "
               f"(similarity {r.score:.2f}) — {r.note[0].lower() + r.note[1:]}")
    ctx.check(code, result, msg,
              {"compare": {"a_label": a_label, "a_value": a, "b_label": _src(ctx, doc_type, doc_field), "b_value": b,
                           "verdict": r.verdict, "score": r.score, "normalized": [r.normalized_a, r.normalized_b]}})


def stage_consistency(ctx: PipelineContext, db: Session):
    _compare_name(ctx, "NAME_COI", "COI", "company_name")
    _compare_name(ctx, "NAME_GST", "GST_CERT", "legal_name")
    _compare_name(ctx, "NAME_BANK", "BANK_PROOF", "account_holder")

    _compare_ids(ctx, "CIN_DOC", "CIN", "cin", "COI", "cin")
    _compare_ids(ctx, "PAN_DOC", "PAN", "pan", "COI", "pan")
    gst_ok = _compare_ids(ctx, "GSTIN_DOC", "GSTIN", "gstin", "GST_CERT", "gstin")
    cert_gstin = V.clean_id(ctx.doc_field("GST_CERT", "gstin"))
    if cert_gstin and len(cert_gstin) == 15:
        company_pans = {p for p in (V.clean_id(ctx.form.get("pan")), V.clean_id(ctx.doc_field("COI", "pan"))) if p}
        cert_pan = cert_gstin[2:12]
        if company_pans and cert_pan not in company_pans:
            ctx.check("GST_CERT_TAXPAYER", P.FAIL,
                      "The GSTIN on the GST certificate is registered to a different PAN — the certificate belongs "
                      "to another legal taxpayer",
                      {"compare": {"a_label": "Company PAN (form / incorporation certificate)",
                                   "a_value": ", ".join(sorted(V.mask(p) for p in company_pans)),
                                   "b_label": "PAN inside certificate GSTIN", "b_value": V.mask(cert_pan),
                                   "verdict": "DIFFERENT"}})
        elif company_pans:
            ctx.check("GST_CERT_TAXPAYER", P.PASS, "GST certificate's GSTIN embeds the company's own PAN"
                      + ("" if gst_ok is not False else " (different GSTIN — e.g. another state registration)"))
    elif ctx.has_doc("GST_CERT"):
        ctx.check("GST_CERT_TAXPAYER", P.SKIP, "Not checked — no GSTIN read from certificate")

    _compare_ids(ctx, "ACCOUNT_DOC", "Bank account number", "bank_account_number", "BANK_PROOF", "account_number",
                 mask_key="account_number")
    _compare_ids(ctx, "IFSC_DOC", "IFSC", "bank_ifsc", "BANK_PROOF", "ifsc")

    if ctx.has_doc("GST_CERT"):
        f = ctx.form
        form_addr = f"{f.get('address_line', '')}, {f.get('city', '')}, {f.get('state', '')} {f.get('pincode', '')}"
        doc_addr = ctx.doc_field("GST_CERT", "principal_address")
        if doc_addr:
            r = compare_addresses(form_addr, doc_addr)
            result = {"MATCH": P.PASS, "PARTIAL": P.WARN}.get(r.verdict, P.FAIL)
            ctx.check("ADDRESS_GST", result, f"{r.verdict.title()}: {r.note}",
                      {"compare": {"a_label": "Registered address (form)", "a_value": form_addr,
                                   "b_label": _src(ctx, "GST_CERT", "principal_address"), "b_value": doc_addr,
                                   "verdict": r.verdict, "score": r.score}})
        else:
            ctx.check("ADDRESS_GST", P.SKIP, "Not compared — address not found on GST certificate")
    else:
        ctx.check("ADDRESS_GST", P.SKIP, "Not compared — GST certificate not available")

    stage_checks = [c for c in ctx.checks if c.stage == ctx.current_stage]
    n_cmp = sum(1 for c in stage_checks if c.result != P.SKIP)
    n_bad = sum(1 for c in stage_checks if c.result in (P.FAIL, P.WARN))
    return f"{n_cmp} comparisons across form and documents — {n_bad} discrepancy(ies)", {}


# ---------------------------------------------------------------- 6. duplicates
def stage_duplicates(ctx: PipelineContext, db: Session):
    gstins = {g for g in (V.clean_id(ctx.form.get("gstin")), V.clean_id(ctx.doc_field("GST_CERT", "gstin"))) if g}
    accounts = {a for a in (V.clean_id(ctx.form.get("bank_account_number")),
                            V.clean_id(ctx.doc_field("BANK_PROOF", "account_number"))) if a}
    pan = V.clean_id(ctx.form.get("pan"))

    hit = db.scalars(select(VendorMaster).where(VendorMaster.gstin.in_(gstins))).first() if gstins else None
    if hit:
        ctx.check("DUP_GSTIN", P.FAIL, f"This GSTIN already belongs to active vendor {hit.vendor_code} ({hit.legal_name})",
                  {"vendor_code": hit.vendor_code, "vendor_name": hit.legal_name})
    else:
        ctx.check("DUP_GSTIN", P.PASS, "GSTIN not found in the vendor master")

    rows = db.scalars(select(VendorMaster).where(VendorMaster.bank_account.in_(accounts))).all() if accounts else []
    others = [r for r in rows if r.gstin not in gstins]
    if others:
        o = others[0]
        ctx.check("DUP_BANK_ACCOUNT", P.FAIL,
                  f"Bank account {V.mask(o.bank_account)} is already registered to a different vendor, "
                  f"{o.vendor_code} ({o.legal_name})",
                  {"vendor_code": o.vendor_code, "vendor_name": o.legal_name, "account": V.mask(o.bank_account)})
    else:
        ctx.check("DUP_BANK_ACCOUNT", P.PASS, "Bank account not used by any other vendor")

    if pan:
        rel = db.scalars(select(VendorMaster).where(VendorMaster.pan == pan,
                                                    VendorMaster.gstin.not_in(gstins or {""}))).first()
        if rel:
            ctx.check("DUP_PAN", P.FAIL, f"Same PAN as existing vendor {rel.vendor_code} ({rel.legal_name}) with a "
                      "different GSTIN — possibly a branch registration", {"vendor_code": rel.vendor_code})
        else:
            ctx.check("DUP_PAN", P.PASS, "PAN not linked to another vendor record")

    prev = db.scalars(select(Case).where(Case.gstin == V.clean_id(ctx.form.get("gstin")), Case.id != ctx.case.id)
                      .order_by(Case.id.desc()).limit(5)).all() if ctx.form.get("gstin") else []
    if prev:
        ctx.check("REPEAT_SUBMISSION", P.WARN,
                  f"{len(prev)} earlier submission(s) for this GSTIN: "
                  + ", ".join(f"{c.ref} ({c.status})" for c in prev) + " — informational, does not affect decision",
                  {"previous": [{"id": c.id, "ref": c.ref, "status": c.status} for c in prev]})
    else:
        ctx.check("REPEAT_SUBMISSION", P.PASS, "First submission for this GSTIN")
    n = db.query(VendorMaster).count()
    return f"Compared against {n} vendors in the vendor master and previous submissions", {"vendor_master_size": n}
