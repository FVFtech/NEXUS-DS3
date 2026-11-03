from __future__ import annotations

from .mock import MockRailAdapter

class StellarRailAdapter(MockRailAdapter):
    def __init__(self) -> None:
        super().__init__(name="stellar", reversible=False)
