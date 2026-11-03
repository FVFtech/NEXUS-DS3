from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

@dataclass(slots=True)
class RailReceipt:
    rail_name: str
    external_reference: str
    accepted: bool
    final: bool
    reversible: bool
    status: str = "SUBMITTED"
    details: dict[str, Any] = field(default_factory=dict)

class RailAdapter(ABC):
    name: str
    reversible: bool = True

    @abstractmethod
    def submit(self, intent) -> RailReceipt:
        raise NotImplementedError

    @abstractmethod
    def confirm(self, external_reference: str) -> RailReceipt:
        raise NotImplementedError

    def reverse(self, external_reference: str) -> RailReceipt:
        raise NotImplementedError("reversal not supported")
