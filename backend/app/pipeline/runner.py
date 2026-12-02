"""Runs the nine stages for a case, persisting each stage as it executes so the
live view can stream progress. Any unexpected exception is contained: the stage
is marked ERROR, a SYSTEM_ERROR check is recorded (which routes the case to
manual review), and processing continues — a case is never auto-approved after
an error and the app never crashes because of one document.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timezone

from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.models import AuditEvent, Case, Check, RunStep
from app.pipeline import stages
from app.pipeline.context import PipelineContext
from app.pipeline.decision import Decision, decide
from app.pipeline.explain import build_explanation
from app.rules import policy as P

log = logging.getLogger("vendorgate.runner")

STAGES: list[tuple[str, str]] = [
    ("intake", "Submission received"),
    ("document_checks", "Document checks"),
    ("extraction", "Text extraction / OCR"),
    ("field_validation", "Field validation"),
    ("consistency", "Cross-document comparison"),
    ("duplicates", "Duplicate check"),
    ("decision", "Decision engine"),
    ("explanation", "Explanation & follow-up"),
    ("save", "Case saved"),
]

_FUNCS = {
    "intake": stages.stage_intake,
    "document_checks": stages.stage_document_checks,
    "extraction": stages.stage_extraction,
    "field_validation": stages.stage_field_validation,
    "consistency": stages.stage_consistency,
    "duplicates": stages.stage_duplicates,
}


def now() -> datetime:
    return datetime.now(timezone.utc)


def create_steps(db, case_id: int) -> None:
    for i, (key, name) in enumerate(STAGES, 1):
        db.add(RunStep(case_id=case_id, seq=i, key=key, name=name, status="QUEUED"))


def _stage_status(ctx: PipelineContext, key: str) -> str:
    results = [c.result for c in ctx.checks if c.stage == key]
    if P.FAIL in results:
        return "ISSUES"
    if P.WARN in results:
        return "WARNING"
    return "PASSED"


def run_case(case_id: int) -> None:
    db = SessionLocal()
    t_start = time.perf_counter()
    try:
        case = db.get(Case, case_id)
        if case is None:
            return
        ctx = PipelineContext(case=case, form=dict(case.form or {}))
        for d in case.documents:
            ctx.documents[d.slot] = d  # latest upload per slot wins
        steps = {s.key: s for s in db.scalars(select(RunStep).where(RunStep.case_id == case_id))}
        db.add(AuditEvent(case_id=case_id, actor="system", event="pipeline.started",
                          details={"policy_version": P.POLICY_VERSION, "llm_enabled": settings.llm_enabled}))
        db.commit()

        decision: Decision | None = None
        persisted = 0
        for key, _name in STAGES:
            step = steps[key]
            if settings.stage_delay_ms:
                time.sleep(settings.stage_delay_ms / 1000)
            step.status, step.started_at = "RUNNING", now()
            db.commit()
            ctx.current_stage = key
            t0 = time.perf_counter()
            try:
                if key in _FUNCS:
                    summary, output = _FUNCS[key](ctx, db)
                    status = _stage_status(ctx, key)
                elif key == "decision":
                    decision = decide(ctx.checks)
                    summary = decision.reason
                    output = {"status": decision.status, "pending_owner": decision.pending_owner,
                              "rule": decision.rule, "driven_by": decision.codes}
                    status = {"APPROVED": "PASSED", "PENDING": "WARNING", "REJECTED": "ISSUES"}[decision.status]
                elif key == "explanation":
                    assert decision is not None
                    case.reviewer_summary, case.follow_up = build_explanation(ctx, decision)
                    gen = case.follow_up["generated_by"]
                    summary = (f"Reviewer summary and {'vendor request' if case.follow_up['items'] else 'vendor message'} "
                               f"drafted ({gen})")
                    output = {"generated_by": gen, "items": len(case.follow_up["items"]),
                              "llm_configured": settings.llm_enabled}
                    status = "PASSED"
                else:  # save
                    assert decision is not None
                    case.status, case.pending_owner = decision.status, decision.pending_owner
                    case.decision_reason, case.decision_codes = decision.reason, decision.codes
                    case.policy_version, case.llm_used = P.POLICY_VERSION, ctx.llm_used
                    case.completed_at = now()
                    case.processing_ms = int((time.perf_counter() - t_start) * 1000)
                    db.add(AuditEvent(case_id=case_id, actor="system", event="decision.recorded",
                                      details={"status": decision.status, "rule": decision.rule,
                                               "pending_owner": decision.pending_owner, "codes": decision.codes}))
                    summary, output, status = f"Case stored with status {decision.status}", {"ref": case.ref}, "PASSED"
            except Exception as exc:  # contain anything unexpected
                log.exception("Stage %s failed for case %s", key, case_id)
                db.rollback()
                case = db.get(Case, case_id)
                ctx.case = case
                ctx.check("SYSTEM_ERROR", P.FAIL, f"Stage '{key}' failed unexpectedly ({type(exc).__name__}); "
                          "case routed to manual review")
                summary, output, status = f"Stage failed: {type(exc).__name__}. Processing continued safely.", {}, "ERROR"
                if key in ("decision", "explanation", "save") and decision is None:
                    decision = decide(ctx.checks)

            # persist new checks from this stage
            for i, c in enumerate(ctx.checks[persisted:], start=persisted + 1):
                db.add(Check(case_id=case_id, seq=i, stage=c.stage, code=c.code, category=c.definition.category,
                             title=c.definition.title, result=c.result, outcome=c.outcome, message=c.message,
                             details=c.details))
            persisted = len(ctx.checks)
            step = db.get(RunStep, step.id)
            step.status, step.finished_at = status, now()
            step.duration_ms = int((time.perf_counter() - t0) * 1000)
            step.summary, step.output = summary, output
            db.add(AuditEvent(case_id=case_id, actor="system", event=f"stage.{key}", details={"status": status}))
            db.commit()

        if not any(c.code == "SYSTEM_ERROR" for c in ctx.checks) or case.status != P.STATUS_PROCESSING:
            return
        # An error happened in 'save' itself — make sure the case does not stay PROCESSING.
        _fail_safe(case_id, "Final save failed")
    except Exception:
        log.exception("Pipeline crashed for case %s", case_id)
        db.rollback()
        _fail_safe(case_id, "Pipeline crashed")
    finally:
        db.close()


def recover_interrupted() -> int:
    """Called at startup. A case still PROCESSING means the server stopped mid-run
    (restart, deploy, crash). Route it to manual review with an explicit reason —
    never leave it hanging and never auto-approve a half-checked vendor."""
    with SessionLocal() as db:
        stuck = db.scalars(select(Case).where(Case.status == P.STATUS_PROCESSING)).all()
        for case in stuck:
            for s in case.steps:
                if s.status in ("RUNNING", "QUEUED"):
                    s.status, s.summary = "ERROR", "Not completed — processing was interrupted by a server restart"
            seq = len(case.checks) + 1
            db.add(Check(case_id=case.id, seq=seq, stage="recovery", code="SYSTEM_ERROR", category="SYSTEM",
                         title=P.CHECKS["SYSTEM_ERROR"].title, result=P.FAIL, outcome=P.REVIEW,
                         message="Processing was interrupted by a server restart; the case was not fully checked"))
            case.status, case.pending_owner = P.STATUS_PENDING, "REVIEW"
            case.decision_reason = ("Pending manual review — processing was interrupted before all checks ran; "
                                    "the case was not auto-approved. Re-submit or review manually.")
            case.decision_codes, case.completed_at = ["SYSTEM_ERROR"], now()
            db.add(AuditEvent(case_id=case.id, actor="system", event="pipeline.interrupted",
                              details={"recovered_at_startup": True}))
        db.commit()
        return len(stuck)


def _fail_safe(case_id: int, why: str) -> None:
    with SessionLocal() as db:
        case = db.get(Case, case_id)
        if case and case.status == P.STATUS_PROCESSING:
            case.status, case.pending_owner = P.STATUS_PENDING, "REVIEW"
            case.decision_reason = f"Pending manual review — {why}; the case was not auto-approved."
            case.completed_at = now()
            db.add(AuditEvent(case_id=case_id, actor="system", event="pipeline.error", details={"reason": why}))
            db.commit()
