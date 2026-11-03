from __future__ import annotations

from decimal import Decimal

from .compliance import ComplianceEngine
from .domain import Account, PolicyDecision, PolicyDecisionType, TransferIntent

class PolicyEngine:
    def __init__(self, compliance: ComplianceEngine, auto_approve_limit: Decimal = Decimal("250000"), hard_deny_limit: Decimal = Decimal("1000000")) -> None:
        self.compliance = compliance
        self.auto_approve_limit = auto_approve_limit
        self.hard_deny_limit = hard_deny_limit

    def evaluate(self, intent: TransferIntent, source: Account, destination: Account) -> PolicyDecision:
        reasons: list[str] = []
        compliance = self.compliance.screen(intent, source, destination)
        reasons.extend(compliance.reasons)

        if intent.amount <= 0:
            return PolicyDecision(PolicyDecisionType.DENY, ["amount must be positive"], intent.rail_preference or "bank", compliance)
        if source.account_id == destination.account_id:
            return PolicyDecision(PolicyDecisionType.DENY, ["source and destination must differ"], intent.rail_preference or "bank", compliance)
        if source.asset != intent.asset or destination.asset != intent.asset:
            return PolicyDecision(PolicyDecisionType.DENY, ["asset mismatch"], intent.rail_preference or "bank", compliance)
        if not source.can_send:
            return PolicyDecision(PolicyDecisionType.DENY, ["source cannot send"], intent.rail_preference or "bank", compliance)
        if not destination.can_receive:
            return PolicyDecision(PolicyDecisionType.DENY, ["destination cannot receive"], intent.rail_preference or "bank", compliance)
        if intent.amount > self.hard_deny_limit:
            return PolicyDecision(PolicyDecisionType.DENY, ["amount exceeds hard limit"], intent.rail_preference or "bank", compliance)
        rail_hint = intent.rail_preference or ("chain" if intent.metadata.get("use_chain") else "bank")
        if compliance.review_required or intent.amount > self.auto_approve_limit:
            reasons.append("manual review threshold reached")
            return PolicyDecision(PolicyDecisionType.HOLD, reasons, rail_hint, compliance)
        return PolicyDecision(PolicyDecisionType.ALLOW, reasons, rail_hint, compliance)
