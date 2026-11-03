from __future__ import annotations

from dataclasses import dataclass

from .domain import ComplianceDecision


@dataclass(slots=True)
class PolicyResult:
    version: str
    decision: ComplianceDecision
    reasons: list[str]
    required_checks: list[str]


class PolicyEngine:
    def __init__(self, version: str = "v1"):
        self.version = version

    def evaluate(self, intent_row, source_account_row, destination_account_row, *, available_liquidity_minor: int | None = None) -> PolicyResult:
        reasons: list[str] = []
        required: list[str] = []
        decision = ComplianceDecision.CLEAR
        if intent_row["currency"] != source_account_row["currency"] or intent_row["currency"] != destination_account_row["currency"]:
            return PolicyResult(self.version, ComplianceDecision.BLOCK, ["currency mismatch"], ["review_currency_mismatch"])
        if intent_row["amount_minor"] <= 0:
            return PolicyResult(self.version, ComplianceDecision.BLOCK, ["amount must be positive"], ["validate_amount"])
        if intent_row["amount_minor"] >= 100_000:
            decision = ComplianceDecision.REVIEW
            reasons.append("amount exceeds auto-clear threshold")
            reasons.append("approver_review")
            required.append("approver_review")
        if available_liquidity_minor is not None and intent_row["amount_minor"] > available_liquidity_minor:
            return PolicyResult(self.version, ComplianceDecision.BLOCK, ["insufficient liquidity"], ["check_liquidity"])
        if intent_row["source_account_id"] == intent_row["destination_account_id"]:
            return PolicyResult(self.version, ComplianceDecision.BLOCK, ["source and destination must differ"], ["check_accounts"])
        return PolicyResult(self.version, decision, reasons, required)
