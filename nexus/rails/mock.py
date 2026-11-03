from __future__ import annotations

from uuid import uuid4

from .base import RailAdapter, RailReceipt

class MockRailAdapter(RailAdapter):
    def __init__(self, name: str = "mock", reversible: bool = True) -> None:
        self.name = name
        self.reversible = reversible
        self._submissions: dict[str, dict[str, str]] = {}

    def submit(self, intent) -> RailReceipt:
        reference = f"{self.name}-{uuid4().hex[:12]}"
        self._submissions[reference] = {"intent_id": intent.intent_id, "status": "SUBMITTED"}
        return RailReceipt(self.name, reference, True, False, self.reversible, "SUBMITTED", {"intent_id": intent.intent_id})

    def confirm(self, external_reference: str) -> RailReceipt:
        if external_reference not in self._submissions:
            raise KeyError(f"unknown rail reference: {external_reference}")
        self._submissions[external_reference]["status"] = "FINALIZED"
        intent_id = self._submissions[external_reference]["intent_id"]
        return RailReceipt(self.name, external_reference, True, True, self.reversible, "FINALIZED", {"intent_id": intent_id})

    def reverse(self, external_reference: str) -> RailReceipt:
        if not self.reversible:
            raise RuntimeError(f"rail {self.name} is not reversible")
        if external_reference not in self._submissions:
            raise KeyError(f"unknown rail reference: {external_reference}")
        self._submissions[external_reference]["status"] = "REVERSED"
        return RailReceipt(self.name, external_reference, True, True, self.reversible, "REVERSED", {})
