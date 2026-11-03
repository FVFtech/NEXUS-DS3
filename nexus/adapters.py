from __future__ import annotations

from dataclasses import dataclass
from uuid import uuid4

from .domain import ProviderStatus
from .utils import canonical_json, sha256_json, utc_now


@dataclass(slots=True)
class AdapterCapabilities:
    name: str
    supports_submit: bool = True
    supports_cancel: bool = False
    supports_webhooks: bool = True
    supports_polling: bool = True
    settlement_finality: str = "test-adapter"
    custody_required: bool = False


class DeterministicTestAdapter:
    capabilities = AdapterCapabilities(name="deterministic-test", supports_cancel=True, settlement_finality="internal-finality")

    def submit(self, intent_row, attempt_no: int, duplicate_mode: bool = False, delay_mode: bool = False) -> dict:
        provider_reference = f"TEST-{intent_row['transfer_intent_id']}-{attempt_no}"
        status = ProviderStatus.PENDING if delay_mode else ProviderStatus.ACCEPTED
        finality = None if delay_mode else "accepted-by-adapter"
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
