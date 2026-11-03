from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .domain import Account, PolicyDecisionType, TransferIntent
from .ledger import CanonicalLedger
from .serialization import to_jsonable

@dataclass(slots=True)
class SettlementResult:
    intent_id: str
    state: str
    policy_decision: str
    rail: str | None = None
    external_reference: str | None = None
    reasons: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)

class SettlementOrchestrator:
    def __init__(self, ledger: CanonicalLedger, policy, rails: dict[str, Any]) -> None:
        self.ledger = ledger
        self.policy = policy
        self.rails = rails

    def process_intent(self, intent: TransferIntent, source: Account, destination: Account) -> SettlementResult:
        decision = self.policy.evaluate(intent, source, destination)
        if decision.decision == PolicyDecisionType.DENY:
            return SettlementResult(intent.intent_id, "DENIED", decision.decision.value, reasons=decision.reasons, details={"policy": to_jsonable(decision)})
        if decision.decision == PolicyDecisionType.HOLD:
            return SettlementResult(intent.intent_id, "EXCEPTION_REVIEW", decision.decision.value, reasons=decision.reasons, details={"policy": to_jsonable(decision)})

        rail_name = decision.rail_hint if decision.rail_hint in self.rails else intent.rail_preference
        adapter = self.rails.get(rail_name) or self.rails.get("bank")
        if adapter is None:
            return SettlementResult(intent.intent_id, "FAILED", decision.decision.value, rail=rail_name, reasons=["no rail adapter available"])

        try:
            self.ledger.reserve(source.account_id, intent.asset, intent.amount, intent.intent_id)
            submitted = adapter.submit(intent)
            confirmed = adapter.confirm(submitted.external_reference)
            if not confirmed.accepted or not confirmed.final:
                raise RuntimeError("rail did not finalize")
            self.ledger.settle(source.account_id, destination.account_id, intent.asset, intent.amount, intent.intent_id)
            return SettlementResult(
                intent.intent_id,
                "FINALIZED",
                decision.decision.value,
                rail=adapter.name,
                external_reference=submitted.external_reference,
                reasons=decision.reasons,
                details={"receipt": to_jsonable(confirmed), "policy": to_jsonable(decision)},
            )
        except Exception as exc:
            try:
                self.ledger.release(source.account_id, intent.asset, intent.amount, intent.intent_id)
            except Exception:
                pass
            return SettlementResult(
                intent.intent_id,
                "FAILED",
                decision.decision.value,
                rail=getattr(adapter, "name", None),
                reasons=decision.reasons + [str(exc)],
                details={"policy": to_jsonable(decision)},
            )
