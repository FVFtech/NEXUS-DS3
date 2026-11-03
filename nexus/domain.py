from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from uuid import uuid4
from typing import Any

def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()

class TransferState(str, Enum):
    CREATED = "CREATED"
    POLICY_CHECKING = "POLICY_CHECKING"
    APPROVED = "APPROVED"
    DENIED = "DENIED"
    FUNDS_RESERVED = "FUNDS_RESERVED"
    ROUTED = "ROUTED"
    SUBMITTED = "SUBMITTED"
    PENDING_CONFIRMATION = "PENDING_CONFIRMATION"
    FINALIZED = "FINALIZED"
    RECONCILED = "RECONCILED"
    FAILED = "FAILED"
    REVERSED = "REVERSED"
    EXCEPTION_REVIEW = "EXCEPTION_REVIEW"

class PolicyDecisionType(str, Enum):
    ALLOW = "ALLOW"
    HOLD = "HOLD"
    DENY = "DENY"

@dataclass(slots=True)
class Account:
    account_id: str
    owner: str
    asset: str = "USD"
    jurisdiction: str = "US"
    can_send: bool = True
    can_receive: bool = True
    status: str = "ACTIVE"
    metadata: dict[str, Any] = field(default_factory=dict)

@dataclass(slots=True)
class TransferIntent:
    source_account_id: str
    destination_account_id: str
    asset: str
    amount: Decimal
    rail_preference: str = "bank"
    memo: str = ""
    jurisdiction: str = "US"
    metadata: dict[str, Any] = field(default_factory=dict)
    intent_id: str = field(default_factory=lambda: uuid4().hex)
    created_at: str = field(default_factory=utc_now)

@dataclass(slots=True)
class ComplianceResult:
    passed: bool
    review_required: bool = False
    reasons: list[str] = field(default_factory=list)

@dataclass(slots=True)
class PolicyDecision:
    decision: PolicyDecisionType
    reasons: list[str] = field(default_factory=list)
    rail_hint: str = "bank"
    compliance: ComplianceResult | None = None
