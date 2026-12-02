"""End-to-end: generated documents -> storage -> extraction/OCR -> rules -> decision."""
import pytest

from app.db import SessionLocal
from app.demo.scenarios import SCENARIOS, SCENARIOS_BY_KEY
from app.models import Case
from app.pipeline.runner import run_case
from app.services import SubmissionForm, create_case


def run_scenario(key: str, mutate_form=None, mutate_files=None) -> Case:
    s = SCENARIOS_BY_KEY[key]
    form = s.form()
    if mutate_form:
        mutate_form(form)
    files = [(slot, name, data) for slot, name, data, _ in s.build_files()]
    if mutate_files:
        files = mutate_files(files)
    with SessionLocal() as db:
        case = create_case(db, SubmissionForm(**form), files, source="demo-scenario", scenario_key=key)
        cid = case.id
    run_case(cid)
    db = SessionLocal()
    case = db.get(Case, cid)
    _ = case.checks, case.steps, case.documents, case.fields  # load before returning
    return case


def failed(case: Case) -> set[str]:
    return {c.code for c in case.checks if c.result == "FAIL"}


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s.key)
def test_scenario_expected_status(scenario):
    case = run_scenario(scenario.key)
    assert case.status == scenario.expected_status, (case.decision_reason, failed(case))
    assert all(s.status != "QUEUED" and s.status != "ERROR" for s in case.steps)
    assert case.follow_up and case.follow_up["generated_by"] == "template"


def test_clean_vendor_uses_ocr_and_matches_names():
    case = run_scenario("clean-vendor")
    bank = next(d for d in case.documents if d.slot == "BANK_PROOF")
    assert bank.extraction_method == "ocr" and bank.ocr_confidence > 0.8
    name_bank = next(c for c in case.checks if c.code == "NAME_BANK")
    assert name_bank.result == "PASS"
    assert failed(case) == set()


def test_missing_document_requests_exactly_that_document():
    case = run_scenario("missing-document")
    assert case.pending_owner == "VENDOR"
    assert failed(case) == {"DOC_REQUIRED"}
    assert any("GST Registration Certificate" in item for item in case.follow_up["items"])


def test_bank_mismatch_goes_to_manual_review_with_both_values():
    case = run_scenario("bank-name-mismatch")
    assert case.pending_owner == "REVIEW"
    c = next(c for c in case.checks if c.code == "NAME_BANK")
    assert c.result == "FAIL" and c.details["compare"]["b_value"] == "HARBOURLINE TRADERS"
    assert c.details["compare"]["verdict"] == "DIFFERENT"


def test_tax_identity_conflict_is_rejected():
    case = run_scenario("tax-identity-conflict")
    assert {"GST_CERT_TAXPAYER", "GSTIN_DOC"} <= failed(case)
    assert "different legal taxpayer" in case.decision_reason or "different PAN" in case.decision_reason


def test_shared_bank_account_rejected_and_notice_does_not_leak_other_vendor():
    case = run_scenario("shared-bank-account")
    assert "DUP_BANK_ACCOUNT" in failed(case)
    assert "Vantage" not in case.follow_up["body"]


def test_rerun_is_deterministic():
    a = run_scenario("bank-name-mismatch")
    b = run_scenario("bank-name-mismatch")
    assert (a.status, a.pending_owner, failed(a)) == (b.status, b.pending_owner, failed(b))
    assert any(c.code == "REPEAT_SUBMISSION" and c.result == "WARN" for c in b.checks)


def test_typo_in_gstin_is_pending_vendor_not_rejected():
    def typo(form):
        g = form["gstin"]
        form["gstin"] = g[:-1] + ("A" if g[-1] != "A" else "B")
    case = run_scenario("clean-vendor", mutate_form=typo)
    assert case.status == "PENDING" and case.pending_owner == "VENDOR"
    assert "GSTIN_FORMAT" in failed(case)


def test_corrupt_and_wrong_type_files_are_handled():
    def break_files(files):
        out = []
        for slot, name, data in files:
            if slot == "COI":
                out.append((slot, name, b"%PDF-1.4 this is not really a pdf"))
            elif slot == "GST_CERT":
                out.append((slot, "certificate.exe", b"MZ\x90\x00binary"))
            else:
                out.append((slot, name, data))
        return out
    case = run_scenario("clean-vendor", mutate_files=break_files)
    assert case.status == "PENDING"
    assert {"DOC_READABLE", "DOC_FILE_VALID"} <= failed(case)
    assert all(s.status != "ERROR" for s in case.steps)


def test_wrong_document_in_slot():
    def swap(files):
        bank = next(d for s, n, d in files if s == "BANK_PROOF")
        return [(s, n, bank if s == "GST_CERT" else d) for s, n, d in files]
    case = run_scenario("clean-vendor", mutate_files=swap)
    assert "DOC_TYPE_MATCH" in failed(case) and case.status == "PENDING"


def test_interrupted_case_is_recovered_to_manual_review():
    from app.pipeline.runner import recover_interrupted
    s = SCENARIOS_BY_KEY["clean-vendor"]
    with SessionLocal() as db:  # created but never run == server died mid-run
        case = create_case(db, SubmissionForm(**s.form()), [], source="demo-scenario")
        cid = case.id
    assert recover_interrupted() >= 1
    with SessionLocal() as db:
        c = db.get(Case, cid)
        assert c.status == "PENDING" and c.pending_owner == "REVIEW"
        assert all(st.status == "ERROR" for st in c.steps)
        assert any(ch.code == "SYSTEM_ERROR" for ch in c.checks)
