from __future__ import annotations

from dataclasses import dataclass

from .mock import MockRailAdapter

@dataclass(slots=True)
class StellarPaymentPath:
    network: str
    asset_code: str
    issuer: str
    memo_type: str

class StellarRailAdapter(MockRailAdapter):
    network_name = "stellar"

    def __init__(self) -> None:
        super().__init__(name="stellar", reversible=False)

    def submit(self, intent):
        receipt = super().submit(intent)
        receipt.details.update({
            "network": self.network_name,
            "asset_code": intent.asset,
            "path": f"stellar::{intent.intent_id}",
        })
        return receipt

    def confirm(self, external_reference: str):
        receipt = super().confirm(external_reference)
        receipt.details.update({
            "network": self.network_name,
            "ledger_sequence": 1,
            "finality": "closed_ledger",
        })
        return receipt
