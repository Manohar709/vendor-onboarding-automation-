"""The LLM is optional and fenced in: these tests simulate a misbehaving model."""
from types import SimpleNamespace

from app.pipeline import explain, stages
from app.pipeline.context import PipelineContext
from app.pipeline.decision import decide
from app.rules import policy as P


def _ctx_missing_doc():
    case = SimpleNamespace(ref="VG-09999", legal_name="Test Co Private Limited")
    ctx = PipelineContext(case=case, form={"contact_name": "Asha"})
    ctx.current_stage = "document_checks"
    ctx.check("DOC_REQUIRED", P.FAIL, "GST certificate missing", {"doc_type": "GST_CERT"})
    ctx.check("DOC_REQUIRED", P.FAIL, "Bank proof missing", {"doc_type": "BANK_PROOF"})
    return ctx


def test_llm_unavailable_uses_template(monkeypatch):
    monkeypatch.setattr(explain.llm, "generate_json", lambda *a, **k: None)
    ctx = _ctx_missing_doc()
    summary, fu = explain.build_explanation(ctx, decide(ctx.checks))
    assert fu["generated_by"] == "template" and len(fu["items"]) == 2
    assert not ctx.llm_used


def test_llm_output_that_drops_an_item_is_rejected(monkeypatch):
    monkeypatch.setattr(explain.llm, "generate_json", lambda *a, **k: {
        "reviewer_summary": "PENDING: documents missing.",
        "email_body": "Dear Asha, please send your GST certificate. Ref VG-09999",  # dropped bank proof item
    })
    ctx = _ctx_missing_doc()
    _, fu = explain.build_explanation(ctx, decide(ctx.checks))
    assert fu["generated_by"] == "template"


def test_llm_malformed_output_is_rejected(monkeypatch):
    monkeypatch.setattr(explain.llm, "generate_json", lambda *a, **k: {"reviewer_summary": 42})
    ctx = _ctx_missing_doc()
    _, fu = explain.build_explanation(ctx, decide(ctx.checks))
    assert fu["generated_by"] == "template"


def test_llm_good_output_is_used_but_findings_kept(monkeypatch):
    monkeypatch.setattr(explain.llm, "generate_json", lambda *a, **k: {
        "reviewer_summary": "Pending: two required documents are missing.",
        "email_body": "Dear Asha,\n\n1. Upload GST certificate.\n2. Upload bank proof.\n\nQuote VG-09999.",
    })
    ctx = _ctx_missing_doc()
    summary, fu = explain.build_explanation(ctx, decide(ctx.checks))
    assert fu["generated_by"].startswith("gemini")
    assert "Deterministic findings" in summary  # the rule-based text is always preserved
    assert ctx.llm_used


def test_llm_extraction_value_not_in_document_is_discarded(monkeypatch):
    text = "Bank Account Confirmation\nAccount Number: 50200044172093\nIFSC Code: DEMO0004417"
    monkeypatch.setattr(stages.llm, "generate_json", lambda *a, **k: {
        "account_holder": "NORTHWIND ANALYTICS PVT LTD",  # hallucinated: not in text
        "ifsc": "DEMO0004417",                              # grounded: present in text
    })
    out = stages._llm_fill("BANK_PROOF", text, ["account_holder", "ifsc"])
    assert "account_holder" not in out
    assert out["ifsc"].value == "DEMO0004417" and out["ifsc"].method == "llm-assisted"


def test_decision_engine_rule_order():
    case = SimpleNamespace(ref="X", legal_name="Y")
    ctx = PipelineContext(case=case, form={})
    ctx.current_stage = "t"
    ctx.check("NAME_BANK", P.FAIL, "review")
    assert decide(ctx.checks).pending_owner == "REVIEW"
    ctx.check("DOC_REQUIRED", P.FAIL, "vendor", {"doc_type": "COI"})
    assert decide(ctx.checks).pending_owner == "VENDOR"
    ctx.check("DUP_BANK_ACCOUNT", P.FAIL, "reject")
    assert decide(ctx.checks).status == "REJECTED"
    ctx2 = PipelineContext(case=case, form={})
    ctx2.current_stage = "t"
    ctx2.check("PAN_NAME_INITIAL", P.WARN, "weak")
    ctx2.check("REPEAT_SUBMISSION", P.WARN, "info")
    assert decide(ctx2.checks).status == "APPROVED"
