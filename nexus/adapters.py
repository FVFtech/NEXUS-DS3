
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from uuid import uuid4

from .domain import ProviderStatus
from .utils import canonical_json, sha256_json, utc_now


class PaymentIntegrationClass(str, Enum):
    SIMULATED = "simulated"
    SANDBOX = "sandbox"
    PRODUCTION = "production"


class BlockchainIntegrationClass(str, Enum):
    SIMULATED = "simulated"
    SANDBOX = "sandbox"
    PRODUCTION = "production"


class PaymentRail(str, Enum):
    ACH = "ACH"
    FEDWIRE = "FEDWIRE"
    FEDNOW = "FEDNOW"
    SWIFT = "SWIFT"
    ISO20022 = "ISO20022"


@dataclass(slots=True)
class AdapterCapabilities:
    name: str
    rail: str
    integration_class: str
    supports_submit: bool = True
    supports_cancel: bool = False
    supports_webhooks: bool = True
    supports_polling: bool = True
    supports_statements: bool = True
    settlement_finality: str = "test-adapter"
    custody_required: bool = False
    requires_sponsoring_institution: bool = False
    provider_finality_fields: list[str] = field(default_factory=list)


@dataclass(slots=True)
class PaymentSubmission:
    transfer_intent_id: str
    provider_hint: str
    source_reference: str
    destination_reference: str
    amount_minor: int
    currency: str
    memo: str
    idempotency_key: str
    correlation_id: str


@dataclass(slots=True)
class PaymentStatus:
    provider_reference: str
    status: str
    finality_evidence: str
    finality_state: str
    adapter_name: str


@dataclass(slots=True)
class PaymentStatementRow:
    provider_reference: str
    status: str
    amount_minor: int
    currency: str
    finality_evidence: str


@dataclass(slots=True)
class PaymentStatement:
    rail: str
    provider_name: str
    generated_at: str
    rows: list[PaymentStatementRow]


@dataclass(slots=True)
class BlockchainTransaction:
    chain_id: str
    network_name: str
    from_address: str
    to_address: str
    value_wei: int
    gas_limit: int
    max_fee_per_gas: int
    nonce: int
    contract_address: str | None = None
    method: str | None = None
    args_json: str = "{}"


@dataclass(slots=True)
class SimulationResult:
    allowed: bool
    gas_estimate: int
    reason: str


@dataclass(slots=True)
class SignatureRequest:
    request_id: str
    chain_id: str
    network_name: str
    from_address: str
    to_address: str
    value_wei: int
    gas_limit: int
    max_fee_per_gas: int
    nonce: int
    contract_address: str | None
    method: str | None
    args_json: str
    digest: str

    def __contains__(self, item: str) -> bool:
        return hasattr(self, item)

    def __getitem__(self, item: str):
        return getattr(self, item)


@dataclass(slots=True)
class BroadcastResult:
    tx_hash: str
    status: str
    nonce: int
    chain_id: str
    network_name: str


@dataclass(slots=True)
class ReceiptResult:
    tx_hash: str
    status: str
    confirmations: int
    reorged: bool


@dataclass(slots=True)
class OnchainEvidence:
    provider_reference: str
    finality_evidence: str
    settlement_finality: str
    tx_hash: str


class DeterministicPaymentAdapter:
    def __init__(self, rail: PaymentRail, sponsor_name: str | None = None, network_access: bool = False, integration_class: PaymentIntegrationClass = PaymentIntegrationClass.SIMULATED):
        if integration_class is not PaymentIntegrationClass.SIMULATED or network_access:
            raise ValueError("A deterministic adapter cannot claim sandbox/production integration or network access")
        self.rail = rail
        self.sponsor_name = sponsor_name
        self.network_access = network_access
        self.integration_class = integration_class
        self.capabilities = AdapterCapabilities(
            name=f"{rail.value.lower()}-deterministic",
            rail=rail.value,
            integration_class=integration_class.value,
            supports_submit=True,
            supports_cancel=rail in {PaymentRail.ACH, PaymentRail.FEDWIRE, PaymentRail.FEDNOW},
            supports_webhooks=True,
            supports_polling=True,
            supports_statements=True,
            settlement_finality=f"{rail.value.lower()}-booked",
            requires_sponsoring_institution=rail in {PaymentRail.ACH, PaymentRail.FEDWIRE, PaymentRail.FEDNOW, PaymentRail.SWIFT},
            provider_finality_fields=["status", "trace", "settlement_time"],
        )
        self._counter = 0
        self._payments: dict[str, PaymentStatus] = {}
        self._statement_rows: list[PaymentStatementRow] = []

    def submit_payment(self, submission: PaymentSubmission) -> PaymentStatus:
        self._counter += 1
        provider_reference = f"{self.rail.value}-{self._counter:06d}"
        status = "SUBMITTED"
        evidence = f"{self.rail.value.lower()}-submission-accepted-finality"
        payment = PaymentStatus(provider_reference=provider_reference, status=status, finality_evidence=evidence, finality_state="PENDING", adapter_name=self.capabilities.name)
        self._payments[provider_reference] = payment
        self._statement_rows.append(PaymentStatementRow(provider_reference=provider_reference, status=status, amount_minor=submission.amount_minor, currency=submission.currency, finality_evidence=evidence))
        return payment

    def lookup_payment(self, provider_reference: str) -> PaymentStatus:
        if provider_reference not in self._payments:
            raise LookupError("payment not found")
        return self._payments[provider_reference]

    def cancel_payment(self, provider_reference: str, reason: str) -> PaymentStatus:
        payment = self.lookup_payment(provider_reference)
        if self.rail not in {PaymentRail.ACH, PaymentRail.FEDWIRE, PaymentRail.FEDNOW}: 
            raise NotImplementedError("cancellation unsupported for this rail")
        cancelled = PaymentStatus(provider_reference=payment.provider_reference, status="CANCELLED", finality_evidence=reason, finality_state="CANCELLED", adapter_name=payment.adapter_name)
        self._payments[provider_reference] = cancelled
        self._statement_rows.append(PaymentStatementRow(provider_reference=provider_reference, status="CANCELLED", amount_minor=0, currency="USD", finality_evidence=reason))
        return cancelled

    def fetch_statement(self) -> PaymentStatement:
        return PaymentStatement(rail=self.rail.value, provider_name=self.capabilities.name, generated_at=utc_now(), rows=list(self._statement_rows))


class DeterministicTestAdapter:
    capabilities = AdapterCapabilities(name="deterministic-test", rail="test", integration_class=PaymentIntegrationClass.SIMULATED.value, supports_cancel=True, settlement_finality="internal-finality")

    def submit(self, intent_row, attempt_no: int, duplicate_mode: bool = False, delay_mode: bool = False) -> dict:
        provider_reference = f"TEST-{intent_row['transfer_intent_id']}-{attempt_no}"
        status = ProviderStatus.PENDING if delay_mode else ProviderStatus.ACCEPTED
        finality = None if delay_mode else "accepted-by-adapter-finality"
        return {
            "provider_reference": provider_reference,
            "provider_status": status.value,
            "finality_evidence": finality,
            "request_hash": sha256_json({"intent": intent_row['transfer_intent_id'], "attempt": attempt_no}),
            "raw": canonical_json({"provider_reference": provider_reference, "status": status.value, "duplicate_mode": duplicate_mode, "delay_mode": delay_mode}),
        }

    def webhook_event(self, provider_reference: str, event_type: str) -> dict:
        return {
            "provider_reference": provider_reference,
            "event_type": event_type,
            "payload_hash": sha256_json({"provider_reference": provider_reference, "event_type": event_type}),
        }


class DeterministicEvmAdapter:
    def __init__(self, chain_id: str, network_name: str, max_fee_per_gas: int):
        self.chain_id = chain_id
        self.network_name = network_name
        self.max_fee_per_gas = max_fee_per_gas
        self.capabilities = AdapterCapabilities(
            name=f"evm-{network_name}",
            rail=network_name,
            integration_class=BlockchainIntegrationClass.SIMULATED.value,
            supports_submit=True,
            supports_cancel=False,
            supports_webhooks=True,
            supports_polling=True,
            supports_statements=False,
            settlement_finality="confirmed-onchain",
            custody_required=False,
            requires_sponsoring_institution=False,
            provider_finality_fields=["block_number", "tx_hash", "status", "confirmations"],
        )
        self._balances: dict[str, int] = {}
        self._authorized_contracts: dict[str, set[str]] = {}
        self._nonce: dict[str, int] = {}
        self._mempool: dict[str, dict] = {}
        self._receipts: dict[str, ReceiptResult] = {}
        self._request_to_tx: dict[str, str] = {}
        self._confirmed: set[str] = set()
        self._block_height = 0
        self._reorged: set[str] = set()

    def validate_network(self, chain_id: str, network_name: str) -> None:
        if chain_id != self.chain_id or network_name != self.network_name:
            raise ValueError("network identity mismatch")

    def seed_balance(self, address: str, balance_wei: int) -> None:
        self._balances[address] = balance_wei

    def authorize_contract(self, contract_address: str, methods: list[str]) -> None:
        self._authorized_contracts[contract_address] = set(methods)

    def simulate_transaction(self, tx: BlockchainTransaction) -> SimulationResult:
        if tx.contract_address:
            methods = self._authorized_contracts.get(tx.contract_address, set())
            if tx.method not in methods:
                raise PermissionError("contract method not authorized")
        if tx.network_name != self.network_name:
            raise ValueError("network identity mismatch")
        if tx.chain_id != self.chain_id:
            raise ValueError("chain identity mismatch")
        if tx.max_fee_per_gas > self.max_fee_per_gas * 100:
            raise ValueError("fee limit exceeded")
        if self._nonce.get(tx.from_address, 0) != tx.nonce:
            raise ValueError("nonce out of sequence")
        if self._balances.get(tx.from_address, 0) < tx.value_wei:
            raise ValueError("insufficient balance")
        gas_estimate = max(21000, tx.gas_limit)
        return SimulationResult(True, gas_estimate, "allowed")

    def request_signature(self, tx: BlockchainTransaction) -> SignatureRequest:
        digest = sha256_json({"chain_id": tx.chain_id, "network_name": tx.network_name, "from": tx.from_address, "to": tx.to_address, "value_wei": tx.value_wei, "gas_limit": tx.gas_limit, "max_fee_per_gas": tx.max_fee_per_gas, "nonce": tx.nonce, "contract_address": tx.contract_address, "method": tx.method, "args_json": tx.args_json})
        return SignatureRequest(str(uuid4()), tx.chain_id, tx.network_name, tx.from_address, tx.to_address, tx.value_wei, tx.gas_limit, tx.max_fee_per_gas, tx.nonce, tx.contract_address, tx.method, tx.args_json, digest)

    def submit_signed_transaction(self, request: SignatureRequest, signature: str) -> BroadcastResult:
        if request.request_id in self._mempool:
            raise ValueError("duplicate submission")
        self._mempool[request.request_id] = {"request": request, "signature": signature, "block": None}
        self._nonce[request.from_address] = request.nonce + 1
        tx_hash = request.digest
        self._request_to_tx[request.request_id] = tx_hash
        self._receipts[tx_hash] = ReceiptResult(tx_hash=tx_hash, status="PENDING", confirmations=0, reorged=False)
        return BroadcastResult(tx_hash=tx_hash, status="PENDING", nonce=request.nonce, chain_id=request.chain_id, network_name=request.network_name)

    def mine_block(self) -> None:
        self._block_height += 1
        for req_id, payload in list(self._mempool.items()):
            request: SignatureRequest = payload["request"]
            tx_hash = request.digest
            self._confirmed.add(tx_hash)
            self._receipts[tx_hash] = ReceiptResult(tx_hash=tx_hash, status="CONFIRMED", confirmations=1, reorged=False)
            self._mempool.pop(req_id, None)

    def poll_receipt(self, tx_hash: str) -> ReceiptResult:
        resolved = self._request_to_tx.get(tx_hash, tx_hash)
        return self._receipts.get(resolved, ReceiptResult(tx_hash=resolved, status="UNKNOWN", confirmations=0, reorged=False))

    def reorg_last_block(self) -> None:
        self._block_height = max(0, self._block_height - 1)
        for tx_hash in list(self._confirmed):
            self._reorged.add(tx_hash)
            self._receipts[tx_hash] = ReceiptResult(tx_hash=tx_hash, status="REORGED", confirmations=0, reorged=True)
            self._confirmed.remove(tx_hash)
        for req_id, payload in list(self._mempool.items()):
            request: SignatureRequest = payload["request"]
            tx_hash = request.digest
            self._receipts[tx_hash] = ReceiptResult(tx_hash=tx_hash, status="REORGED", confirmations=0, reorged=True)

    def reconcile_onchain(self, tx_hash: str) -> OnchainEvidence:
        receipt = self.poll_receipt(tx_hash)
        finality = "onchain-confirmed" if receipt.status == "CONFIRMED" else "onchain-unconfirmed"
        return OnchainEvidence(provider_reference=tx_hash, finality_evidence=finality, settlement_finality=self.capabilities.settlement_finality, tx_hash=tx_hash)
