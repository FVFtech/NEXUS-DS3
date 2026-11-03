from __future__ import annotations

from dataclasses import dataclass

from .mock import MockRailAdapter

@dataclass(slots=True)
class CantonSettlementProof:
    network: str
    contract_id: str
    finality_height: int
    party_a: str
    party_b: str

class CantonRailAdapter(MockRailAdapter):
    network_name = "canton"

    def __init__(self) -> None:
        super().__init__(name="canton", reversible=False)

    def submit(self, intent):
        receipt = super().submit(intent)
        receipt.details.update({
            "network": self.network_name,
            "contract_id": f"canton::{intent.intent_id}",
            "finality_height": 1,
        })
        return receipt

    def confirm(self, external_reference: str):
        receipt = super().confirm(external_reference)
        receipt.details.update({
            "network": self.network_name,
            "finality_height": 2,
            "finality": "deterministic",
        })
        return receipt
