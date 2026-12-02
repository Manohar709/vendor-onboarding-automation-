"""Reviewer summary + vendor follow-up message.

A deterministic template always produces both. If Gemini is configured, it may
*rewrite* them for tone — but it only sees the structured findings (with
identifiers already masked) and its output is rejected if it drops any of the
required action items or contradicts the decision.
"""
from __future__ import annotations

from app import llm
from app.pipeline.context import CheckResult, PipelineContext
from app.pipeline.decision import Decision
from app.rules import policy as P

DOC = P.DOC_TYPES


def vendor_action(c: CheckResult) -> str | None:
    """Vendor-facing request for a failed check, or None if it is internal-only."""
    d = c.details or {}
    slot = d.get("doc_type")
    cmp_ = d.get("compare") or {}
    code = c.code
    if code == "FORM_REQUIRED_FIELDS":
        return "Please complete the following fields in the form: " + ", ".join(d.get("missing", [])) + "."
    if code == "DOC_REQUIRED":
        return f"Please upload your {DOC[slot]}."
    if code == "DOC_FILE_VALID":
        return f"Please re-upload your {DOC.get(slot, 'document')} — {c.message.split(': ', 1)[-1]}"
    if code == "DOC_TYPE_MATCH":
        return (f"The file uploaded as your {DOC[slot]} appears to be a different document. "
                f"Please upload the {DOC[slot]}.")
    if code == "DOC_READABLE":
        return (f"We could not read your {DOC.get(slot, 'document')}. Please upload a clearer copy "
                "(a digital PDF, or a scan at 300 dpi with all text visible).")
    if code == "BANK_PROOF_RECENT":
        return f"Please provide a bank confirmation letter issued within the last {P.BANK_PROOF_MAX_AGE_DAYS} days."
    if code in ("GSTIN_FORMAT", "PAN_FORMAT", "CIN_FORMAT", "IFSC_FORMAT", "ACCOUNT_FORMAT", "PIN_FORMAT",
                "CONTACT_EMAIL", "CONTACT_PHONE"):
        label = P.CHECKS[code].title.replace(" format & checksum", "").replace(" format (company)", "").replace(" format", "")
        return f"Please check and correct the {label} you entered: {c.message}."
    if code == "GSTIN_DOC":
        return ("The GSTIN on the GST certificate you uploaded does not match the GSTIN entered in the form. "
                "Please upload the certificate for the GSTIN you entered, or correct the form.")
    if code == "CIN_DOC":
        return "The CIN in the form does not match your Certificate of Incorporation. Please correct it."
    if code == "ACCOUNT_DOC":
        return ("The bank account number in the form does not match your bank confirmation document. "
                "Please confirm the correct account and upload matching proof.")
    if code == "IFSC_DOC":
        return "The IFSC in the form does not match your bank confirmation document. Please correct it."
    # Review items the vendor can help clarify (sent only after a reviewer approves the draft)
    if code == "NAME_BANK":
        return (f"The bank account holder name on your bank document (“{cmp_.get('b_value')}”) does not match "
                f"your registered company name. Payments can only be made to an account held in the company's legal "
                "name — please provide confirmation for such an account.")
    if code in ("NAME_COI", "NAME_GST"):
        return (f"The company name on your {DOC['COI' if code == 'NAME_COI' else 'GST_CERT']} does not exactly match "
                "the legal name entered. Please confirm the exact registered legal name.")
    if code == "ADDRESS_GST":
        return "Please confirm your registered address; it differs from the principal place of business on your GST certificate."
    if code == "GSTIN_STATE":
        return "Please confirm which state your GST registration belongs to; it differs from your registered address."
    return None  # OCR_CONFIDENCE, DOC_KEY_FIELDS, DUP_PAN, SYSTEM_ERROR... are internal


REJECTION_TEXT = {
    "GST_CERT_TAXPAYER": "the GST registration certificate provided is not issued to the company named in the application",
    "DUP_GSTIN": "this company is already registered as a vendor with us; changes to an existing vendor must go "
                 "through your procurement contact",
    # Deliberately vague: telling a potential fraudster which account matched would tip them off.
    "DUP_BANK_ACCOUNT": "the bank account details provided cannot be accepted for this registration",
}


def build_template(ctx: PipelineContext, decision: Decision) -> tuple[str, dict]:
    case, form = ctx.case, ctx.form
    failed = [c for c in ctx.checks if c.result == P.FAIL]
    warned = [c for c in ctx.checks if c.result == P.WARN]
    ran = [c for c in ctx.checks if c.result != P.SKIP]

    # ---- reviewer summary (internal, plain language)
    lines = [f"{decision.status}{' — awaiting ' + ('vendor' if decision.pending_owner == 'VENDOR' else 'manual review') if decision.pending_owner else ''}"
             f" ({decision.rule}).",
             f"{len(ran)} checks ran: {sum(c.result == P.PASS for c in ran)} passed, {len(failed)} failed, "
             f"{len(warned)} warnings."]
    for c in failed:
        lines.append(f"• [{c.outcome.replace('_', ' ').title()}] {c.definition.title}: {c.message}")
    for c in warned:
        lines.append(f"• [Warning] {c.definition.title}: {c.message}")
    if decision.status == P.STATUS_APPROVED:
        lines.append("Next step: reviewer may activate the vendor in the vendor master.")
    elif decision.status == P.STATUS_REJECTED:
        lines.append("Next step: confirm the rejection and send the notice below; do not create the vendor.")
    elif decision.pending_owner == "VENDOR":
        lines.append("Next step: send the follow-up request below; the case is re-run when the vendor resubmits.")
    else:
        lines.append("Next step: a reviewer must examine the flagged items and record a review note.")
    lines.append("Note: identifiers were checked for format/checksum and consistency only; "
                 "no government registry or bank verification was performed.")
    summary = "\n".join(lines)

    # ---- vendor message
    name = form.get("contact_name") or "Vendor team"
    items: list[str] = []
    if decision.status == P.STATUS_REJECTED:
        reasons = [REJECTION_TEXT.get(c.code, c.definition.title.lower()) for c in failed if c.outcome == P.REJECT]
        subject = f"Vendor registration {case.ref} — unable to proceed"
        body = (f"Dear {name},\n\nThank you for submitting your vendor registration for {case.legal_name}. "
                f"We are unable to proceed with the registration as submitted because {reasons[0]}.\n\n"
                "If you believe this is an error, please reply to this email and our procurement team will review it."
                "\n\nRegards,\nVendor Onboarding Team")
        items = reasons
    elif decision.status == P.STATUS_PENDING:
        seen = set()
        for c in failed:
            a = vendor_action(c)
            if a and a not in seen:
                seen.add(a)
                items.append(a)
        subject = f"Action required: vendor registration {case.ref}"
        if items:
            numbered = "\n".join(f"{i}. {t}" for i, t in enumerate(items, 1))
            body = (f"Dear {name},\n\nThank you for your vendor registration for {case.legal_name}. "
                    f"Before we can complete it, we need the following:\n\n{numbered}\n\n"
                    f"Please reply with the requested information or resubmit through the vendor portal quoting "
                    f"{case.ref}.\n\nRegards,\nVendor Onboarding Team")
        else:
            body = (f"Dear {name},\n\nThank you for your vendor registration for {case.legal_name}. "
                    "Your application is being reviewed by our procurement team; no action is needed from you "
                    "at this time.\n\nRegards,\nVendor Onboarding Team")
    else:
        subject = f"Vendor registration {case.ref} approved"
        body = (f"Dear {name},\n\nYour vendor registration for {case.legal_name} has passed our onboarding checks. "
                "Our procurement team will confirm activation shortly.\n\nRegards,\nVendor Onboarding Team")
    follow_up = {
        "subject": subject, "body": body, "items": items, "generated_by": "template",
        "status": "DRAFT",
        "requires_reviewer_approval": decision.status == P.STATUS_REJECTED or decision.pending_owner == "REVIEW",
    }
    return summary, follow_up


def polish_with_llm(ctx: PipelineContext, decision: Decision, summary: str, follow_up: dict) -> tuple[str, dict, bool]:
    """Optional rewrite for tone. Facts come only from the template output (already masked)."""
    prompt = (
        "You are helping a procurement team. Rewrite the two texts below to be clear, concise and professional.\n"
        "STRICT RULES: do not add facts, numbers, names or reasons that are not in the input; keep every numbered "
        "item; do not change the decision; do not claim any registry or bank verification happened.\n"
        'Return JSON: {"reviewer_summary": string (max 90 words, plain text), "email_body": string}.\n\n'
        f"DECISION: {decision.status}\n\nREVIEWER SUMMARY (facts):\n{summary}\n\nVENDOR EMAIL DRAFT:\n{follow_up['body']}"
    )
    data = llm.generate_json(prompt)
    if not data:
        return summary, follow_up, False
    new_summary, new_body = data.get("reviewer_summary"), data.get("email_body")
    if not isinstance(new_summary, str) or not isinstance(new_body, str):
        return summary, follow_up, False
    # Guardrails: decision word present, case ref kept, no requested item dropped.
    if decision.status.lower() not in new_summary.lower() and decision.status != "PENDING":
        return summary, follow_up, False
    if follow_up["items"] and len([ln for ln in new_body.splitlines() if ln.strip()[:2].rstrip(".").isdigit()]) < len(follow_up["items"]) \
            and decision.status == P.STATUS_PENDING:
        return summary, follow_up, False
    if ctx.case.ref and ctx.case.ref not in new_body and ctx.case.ref in follow_up["body"]:
        return summary, follow_up, False
    fu = dict(follow_up, body=new_body.strip(), generated_by="gemini (template-grounded)")
    return new_summary.strip() + "\n\n— Deterministic findings —\n" + summary, fu, True


def build_explanation(ctx: PipelineContext, decision: Decision) -> tuple[str, dict]:
    summary, follow_up = build_template(ctx, decision)
    summary, follow_up, used = polish_with_llm(ctx, decision, summary, follow_up)
    ctx.llm_used = ctx.llm_used or used
    return summary, follow_up
