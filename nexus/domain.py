from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any
from uuid import uuid4


class Role(str, Enum):
    VIEWER = "Viewer"
    OPERATOR = "Operator"
    APPROVER = "Approver"
    ADMIN = "Admin"


class TransferState(str, Enum):
    RECEIVED = "RECEIVED"
    VALIDATED = "VALIDATED"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    APPROVED = "APPROVED"
    RESERVED = "RESERVED"
    SUBMISSION_PENDING = "SUBMISSION_PENDING"
    SUBMITTED = "SUBMITTED"
    EXTERNAL_PENDING = "EXTERNAL_PENDING"
    CONFIRMED = "CONFIRMED"
    RECONCILED = "RECONCILED"
    REJECTED = "REJECTED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    UNKNOWN = "UNKNOWN"


class ApprovalDecision(str, Enum):
    APPROVE = "APPROVE"
    REJECT = "REJECT"
    REQUEST_CHANGES = "REQUEST_CHANGES"


class ProviderStatus(str, Enum):
    ACCEPTED = "ACCEPTED"
    PENDING = "PENDING"
    REJECTED = "REJECTED"
    DUPLICATE = "DUPLICATE"
    DELAYED = "DELAYED"
    UNKNOWN = "UNKNOWN"


class ComplianceDecision(str, Enum):
    CLEAR = "CLEAR"
    REVIEW = "REVIEW"
    BLOCK = "BLOCK"


@dataclass(slots=True)
class Institution:
    institution_id: str
    name: str
    default_currency: str
    jurisdiction: str
    status: str = "ACTIVE"
    custody_mode: bool = False
    signing_mode: str = "non-custodial"
    legal_entity_id: str | None = None


@dataclass(slots=True)
class User:
    user_id: str
    institution_id: str
    email: str
    role: Role
    password_salt: str
    password_hash: str
    status: str = "ACTIVE"


@dataclass(slots=True)
class Account:
    account_id: str
    institution_id: str
    name: str
    currency: str
    bucket_kind: str = "cash"
    status: str = "ACTIVE"


@dataclass(slots=True)
class TransferIntent:
    transfer_intent_id: str
    institution_id: str
    source_account_id: str
    destination_account_id: str
    amount_minor: int
    currency: str
    memo: str
    provider_hint: str
    idempotency_key: str
    request_hash: str
    requestor_user_id: str
    state: TransferState = TransferState.RECEIVED
    risk_flags: list[str] = field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""


@dataclass(slots=True)
class PolicySnapshot:
    policy_snapshot_id: str
    transfer_intent_id: str
    policy_version: str
    inputs: dict[str, Any]
    decision: ComplianceDecision
    reasons: list[str]
    expires_at: str


@dataclass(slots=True)
class Approval:
    approval_id: str
    transfer_intent_id: str
    approver_user_id: str
    decision: ApprovalDecision
    reason: str
    policy_snapshot_id: str
    signed_at: str


@dataclass(slots=True)
class Reservation:
    reservation_id: str
    transfer_intent_id: str
    source_account_id: str
    amount_minor: int
    currency: str
    status: str = "HELD"
    hold_journal_id: str = ""
    release_journal_id: str = ""


@dataclass(slots=True)
class ProviderExecution:
    provider_execution_id: str
    transfer_intent_id: str
    adapter_name: str
    attempt_no: int
    request_hash: str
    provider_reference: str
    provider_status: ProviderStatus
    finality_evidence: str | None
    created_at: str


@dataclass(slots=True)
class ProviderReceipt:
    provider_receipt_id: str
    provider_execution_id: str
    provider_reference: str
    event_type: str
    payload_hash: str
    received_at: str


@dataclass(slots=True)
class ReconciliationRecord:
    reconciliation_record_id: str
    transfer_intent_id: str
    provider_reference: str
    match_status: str
    discrepancy_code: str | None = None
    matched_at: str | None = None


@dataclass(slots=True)
class ComplianceCase:
    compliance_case_id: str
    transfer_intent_id: str
    type: str
    severity: str
    status: str
    owner_queue: str
    decision: str | None = None
    evidence_refs: list[str] = field(default_factory=list)


@dataclass(slots=True)
class AuditEvent:
    audit_event_id: str
    institution_id: str
    actor_user_id: str | None
    entity_type: str
    entity_id: str
    event_type: str
    correlation_id: str
    causation_id: str | None
    before_json: str | None
    after_json: str | None
    created_at: str


@dataclass(slots=True)
class JournalEntry:
    journal_entry_id: str
    journal_id: str
    institution_id: str
    account_id: str
    direction: str
    amount_minor: int
    currency: str
    source_type: str
    source_id: str
    created_at: str
