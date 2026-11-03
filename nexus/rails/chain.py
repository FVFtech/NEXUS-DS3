from __future__ import annotations

from .mock import MockRailAdapter

class ChainRailAdapter(MockRailAdapter):
    def __init__(self) -> None:
        super().__init__(name="chain", reversible=False)
