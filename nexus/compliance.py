from __future__ import annotations

from dataclasses import dataclass
from uuid import uuid4

from .domain import ComplianceDecision
from .utils import utc_now


@dataclass(slots=True)
class ComplianceResult:
    decision: ComplianceDecision
    type: str
    severity: str
    owner_queue: str
    evidence_refs: list[str]
    case_id: str | None = None


class ComplianceEngine:
    def assess(self, conn, intent_row) -> ComplianceResult:
        evidence = []
        if "sanctions" in (intent_row["memo"] or "").lower():
            case_id = str(uuid4())
            conn.execute(
                "INSERT INTO compliance_cases (compliance_case_id, transfer_intent_id, type, severity, status, owner_queue, decision, evidence_refs_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (case_id, intent_row["transfer_intent_id"], "SANCTIONS", "HIGH", "OPEN", "compliance-queue", None, "[]"),
            )
            return ComplianceResult(ComplianceDecision.REVIEW, "SANCTIONS", "HIGH", "compliance-queue", evidence, case_id)
        return ComplianceResult(ComplianceDecision.CLEAR, "NONE", "LOW", "compliance-queue", evidence)
