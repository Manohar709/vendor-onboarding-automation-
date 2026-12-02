"""Deterministic decision engine. Pure function of the check results.

Rule order (first match wins):
  R1  any FAILED check whose policy outcome is REJECT          -> REJECTED
  R2  any FAILED check whose outcome is PENDING_VENDOR         -> PENDING (owner: VENDOR)
  R3  any FAILED check whose outcome is PENDING_REVIEW         -> PENDING (owner: REVIEW)
  R4  otherwise (WARN / SKIP / informational only)             -> APPROVED

No LLM is involved. Outcomes per check live in app/rules/policy.py.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.pipeline.context import CheckResult
from app.rules import policy as P


@dataclass
class Decision:
    status: str
    pending_owner: str | None
    rule: str
    reason: str
    codes: list[str]


def _titles(checks: list[CheckResult]) -> str:
    seen, out = set(), []
    for c in checks:
        if c.code not in seen:
            seen.add(c.code)
            out.append(c.definition.title)
    return "; ".join(out)


def decide(checks: list[CheckResult]) -> Decision:
    rejects = [c for c in checks if c.outcome == P.REJECT]
    vendor = [c for c in checks if c.outcome == P.VENDOR]
    review = [c for c in checks if c.outcome == P.REVIEW]
    warns = [c for c in checks if c.result == P.WARN or (c.result == P.FAIL and c.outcome == P.NONE)]

    if rejects:
        return Decision(P.STATUS_REJECTED, None, "R1 hard-failure rule",
                        f"Rejected — hard-failure policy triggered: {_titles(rejects)}. "
                        + rejects[0].message + ".",
                        [c.code for c in rejects])
    if vendor:
        extra = f" Also flagged for reviewer: {_titles(review)}." if review else ""
        return Decision(P.STATUS_PENDING, "VENDOR", "R2 vendor action required",
                        f"Pending — {len(vendor)} item(s) need action from the vendor: {_titles(vendor)}.{extra}",
                        [c.code for c in vendor + review])
    if review:
        return Decision(P.STATUS_PENDING, "REVIEW", "R3 manual review required",
                        f"Pending manual review — not auto-approved because: {_titles(review)}. "
                        + review[0].message + ".",
                        [c.code for c in review])
    blocking = sum(1 for c in checks if c.result == P.PASS)
    note = f" {len(warns)} non-blocking warning(s) noted." if warns else ""
    return Decision(P.STATUS_APPROVED, None, "R4 all blocking checks passed",
                    f"Approved — all {blocking} checks that ran passed; no blocking issues.{note}", [])
