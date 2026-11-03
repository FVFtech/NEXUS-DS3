from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from .domain import Account, ComplianceResult, TransferIntent

class ComplianceEngine:
    def __init__(self, travel_rule_threshold: Decimal = Decimal("1000")) -> None:
        self.travel_rule_threshold = travel_rule_threshold

    def screen(self, intent: TransferIntent, source: Account, destination: Account) -> ComplianceResult:
        reasons: list[str] = []
        if intent.metadata.get("sanctions_hit"):
            return ComplianceResult(False, False, ["sanctions hit"])
        if source.status != "ACTIVE":
            return ComplianceResult(False, False, ["source account inactive"])
        if destination.status != "ACTIVE":
            return ComplianceResult(False, False, ["destination account inactive"])
        if intent.amount >= self.travel_rule_threshold and not intent.metadata.get("travel_rule_complete", False):
            reasons.append("travel rule packet required")
            return ComplianceResult(True, True, reasons)
        if intent.metadata.get("manual_review", False):
            reasons.append("manual review requested")
            return ComplianceResult(True, True, reasons)
        return ComplianceResult(True, False, reasons)
