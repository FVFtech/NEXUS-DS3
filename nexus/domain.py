
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Role(str, Enum):
    VIEWER = "Viewer"
    OPERATOR = "Operator"
    APPROVER = "Approver"
    ADMIN = "Admin"
    RECONCILER = "Reconciler"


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


class LedgerBoundary(str, Enum):
    CASH = "cash"
    RESERVES = "reserves"
    FEES = "fees"
    FX = "fx"
    SETTLEMENT = "settlement"
    ESCROW = "escrow"


class AccountKind(str, Enum):
    CASH = "cash"
    BANK_REFERENCE = "bank_reference"
    WALLET = "wallet"
    BENEFICIARY = "beneficiary"
    ESCROW = "escrow"
    RESERVE = "reserve"


class ReferenceKind(str, Enum):
    BANK_ACCOUNT = "bank_account"
    BLOCKCHAIN_ADDRESS = "blockchain_address"


class ProviderCommandKind(str, Enum):
    PAYMENT = "payment"
    CANCEL = "cancel"
    RECALL = "recall"
    STATEMENT = "statement"
    WEBHOOK = "webhook"


class SettlementObservationKind(str, Enum):
    CONFIRMED = "CONFIRMED"
    RECONCILED = "RECONCILED"
    EXCEPTION = "EXCEPTION"


class EscrowAuthority(str, Enum):
    NONE = "none"
    OPERATOR = "operator"
    APPROVER = "approver"
    COMPLIANCE = "compliance"
    MULTI_SIG = "multi_sig"
    COURT_ORDER = "court_order"


@dataclass(slots=True)
class LegalEntity:
    legal_entity_id: str
    institution_id: str
    name: str
    jurisdiction: str
    registration_number: str | None = None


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
class Tenant:
    tenant_id: str
    institution_id: str
    name: str
    status: str = "ACTIVE"
    data_retention_policy: str = "default"


@dataclass(slots=True)
class Counterparty:
    counterparty_id: str
    institution_id: str
    name: str
    jurisdiction: str
    risk_rating: str = "unknown"
    status: str = "ACTIVE"


@dataclass(slots=True)
class User:
    user_id: str
    institution_id: str
    tenant_id: str | None
    email: str
    role: Role
    password_salt: str
    password_hash: str
    status: str = "ACTIVE"


@dataclass(slots=True)
class Asset:
    asset_id: str
    institution_id: str
    symbol: str
    name: str
    kind: str
    decimals: int = 2
    ledger_boundary: LedgerBoundary = LedgerBoundary.CASH


@dataclass(slots=True)
class Currency:
    currency_code: str
    decimals: int = 2
    minor_unit_name: str = "minor unit"


@dataclass(slots=True)
class BankAccountReference:
    reference_id: str
    institution_id: str
    account_holder_name: str
    bank_name: str
    routing_number: str
    account_number_masked: str
    ownership_status: str = "verified"
    balance_source: str = "external"
    control_rights: str = "read_only"
    finality_semantics: str = "bank_finality"
    reference_kind: ReferenceKind = ReferenceKind.BANK_ACCOUNT


@dataclass(slots=True)
class Wallet:
    wallet_id: str
    institution_id: str
    address: str
    chain_id: str
    ownership_status: str = "verified"
    control_rights: str = "user_signed"
    finality_semantics: str = "blockchain_finality"
    reference_kind: ReferenceKind = ReferenceKind.BLOCKCHAIN_ADDRESS


@dataclass(slots=True)
class Beneficiary:
    beneficiary_id: str
    institution_id: str
    display_name: str
    reference_id: str
    reference_kind: ReferenceKind
    status: str = "ACTIVE"


@dataclass(slots=True)
class Account:
    account_id: str
    institution_id: str
    name: str
    currency: str
    bucket_kind: str = "cash"
    account_kind: AccountKind = AccountKind.CASH
    status: str = "ACTIVE"
    tenant_id: str | None = None
    counterparty_id: str | None = None
    legal_entity_id: str | None = None


@dataclass(slots=True)
class Quote:
    quote_id: str
    transfer_intent_id: str
    currency: str
    amount_minor: int
    fee_minor: int
    fx_rate_numerator: int = 1
    fx_rate_denominator: int = 1
    expires_at: str = ""
    quote_version: str = "v1"


@dataclass(slots=True)
class TransferIntent:
    transfer_intent_id: str
    institution_id: str
    tenant_id: str | None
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
class Reservation:
    reservation_id: str
    transfer_intent_id: str
    source_account_id: str
    amount_minor: int
    currency: str
    status: str = "HELD"
    hold_journal_id: str = ""
    release_journal_id: str = ""
    limit_name: str | None = None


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
class ProviderCommand:
    provider_command_id: str
    transfer_intent_id: str
    command_kind: ProviderCommandKind
    adapter_name: str
    request_hash: str
    external_reference: str | None = None
    created_at: str = ""


@dataclass(slots=True)
class ExternalReference:
    external_reference_id: str
    provider_command_id: str
    provider_name: str
    reference_value: str
    received_at: str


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
    fee_minor: int = 0
    fx_rate_numerator: int = 1
    fx_rate_denominator: int = 1
    adjustment_of: str | None = None


@dataclass(slots=True)
class Posting:
    posting_id: str
    journal_entry_id: str
    ledger_boundary: LedgerBoundary
    debit_account_id: str | None
    credit_account_id: str | None
    amount_minor: int
    currency: str


@dataclass(slots=True)
class Position:
    position_id: str
    account_id: str
    asset_id: str
    quantity_minor: int
    currency: str
    updated_at: str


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
class SettlementObservation:
    settlement_observation_id: str
    transfer_intent_id: str
    kind: SettlementObservationKind
    observed_at: str
    provider_reference: str | None = None
    detail: str | None = None


@dataclass(slots=True)
class ReconciliationException:
    reconciliation_exception_id: str
    transfer_intent_id: str
    provider_reference: str
    reason: str
    status: str = "OPEN"


@dataclass(slots=True)
class EscrowCondition:
    escrow_condition_id: str
    transfer_intent_id: str
    condition_type: str
    release_authority: EscrowAuthority
    satisfied: bool = False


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
