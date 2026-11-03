from __future__ import annotations

from .mock import MockRailAdapter

class CantonRailAdapter(MockRailAdapter):
    def __init__(self) -> None:
        super().__init__(name="canton", reversible=False)
