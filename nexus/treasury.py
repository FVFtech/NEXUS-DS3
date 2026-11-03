from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from statistics import mean, pstdev

@dataclass(slots=True)
class LiquidityRecommendation:
    average_outflow: str
    volatility: str
    minimum_buffer: str
    sweep_amount: str

class TreasuryOptimizer:
    def recommend(self, historical_outflows: list[Decimal], safety_multiplier: Decimal = Decimal("1.5")) -> LiquidityRecommendation:
        if not historical_outflows:
            zero = Decimal("0")
            return LiquidityRecommendation("0", "0", "0", "0")
        values = [Decimal(str(value)) for value in historical_outflows]
        avg = Decimal(str(mean(values)))
        vol = Decimal(str(pstdev(values))) if len(values) > 1 else Decimal("0")
        minimum_buffer = avg + (vol * safety_multiplier)
        sweep_amount = max(Decimal("0"), avg - minimum_buffer)
        return LiquidityRecommendation(str(avg), str(vol), str(minimum_buffer), str(sweep_amount))
