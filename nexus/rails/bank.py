from __future__ import annotations

from .mock import MockRailAdapter

class BankRailAdapter(MockRailAdapter):
    def __init__(self) -> None:
        super().__init__(name="bank", reversible=True)
