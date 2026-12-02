from __future__ import annotations

from dataclasses import dataclass, field

from app.models import Case, Document
from app.pipeline.parsers import FieldValue
from app.rules import policy


@dataclass
class CheckResult:
    stage: str
    code: str
    result: str          # PASS | WARN | FAIL | SKIP
    message: str
    details: dict | None = None

    @property
    def definition(self) -> policy.CheckDef:
        return policy.CHECKS[self.code]

    @property
    def outcome(self) -> str:
        """Effect on the case. Only FAIL results carry the policy outcome."""
        return self.definition.on_fail if self.result == policy.FAIL else policy.NONE


@dataclass
class PipelineContext:
    case: Case
    form: dict
    documents: dict[str, Document] = field(default_factory=dict)       # by slot (latest upload per slot)
    texts: dict[str, str] = field(default_factory=dict)                # slot -> extracted text (in memory only)
    fields: dict[str, dict[str, FieldValue]] = field(default_factory=dict)  # detected doc type -> fields
    checks: list[CheckResult] = field(default_factory=list)
    current_stage: str = ""
    llm_used: bool = False

    def check(self, code: str, result: str, message: str, details: dict | None = None) -> CheckResult:
        assert code in policy.CHECKS, f"Unknown check code {code} — add it to policy.CHECKS"
        c = CheckResult(self.current_stage, code, result, message, details)
        self.checks.append(c)
        return c

    def doc_field(self, doc_type: str, name: str) -> str | None:
        fv = self.fields.get(doc_type, {}).get(name)
        return fv.value if fv else None

    def has_doc(self, doc_type: str) -> bool:
        return doc_type in self.fields
