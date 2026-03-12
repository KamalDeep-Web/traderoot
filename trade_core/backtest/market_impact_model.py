"""Simple deterministic market impact model for backtesting.

The model computes a price impact based on order size relative to market volume:

    impact = impact_coefficient * (order_size / market_volume)

Impact is capped by `max_impact_bps`.

The model is lightweight and deterministic; no external dependencies.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Dict, Any


@dataclass
class MarketImpactConfig:
    """Configuration for market impact model.

    impact_coefficient: multiplier applied to order_size/market_volume
    max_impact_bps: maximum impact in basis points (1 bps = 1/10000)
    enable_market_impact: toggle to enable/disable impact
    """

    impact_coefficient: float = 0.05
    max_impact_bps: float = 20.0
    enable_market_impact: bool = True


class MarketImpactModel:
    """Apply market impact to a price given order and market volume.

    Methods are deterministic and stateless.
    """

    def __init__(self, config: Optional[MarketImpactConfig] = None) -> None:
        self.config = config or MarketImpactConfig()

    def apply_impact(self, order: Dict[str, Any], market_volume: Optional[float], base_price: float, side: str, executed_qty: float) -> float:
        """Return adjusted price after market impact.

        - `order`: order dict (may include order_id)
        - `market_volume`: market volume to base impact on (None disables impact)
        - `base_price`: price after spread/slippage
        - `side`: 'BUY' or 'SELL'
        - `executed_qty`: quantity being executed for impact calculation
        """
        if not self.config.enable_market_impact:
            return float(base_price)

        if market_volume is None or market_volume <= 0:
            return float(base_price)

        # compute raw impact fraction
        try:
            ratio = float(executed_qty) / float(market_volume)
        except Exception:
            return float(base_price)

        impact = float(self.config.impact_coefficient) * ratio

        # cap impact by max_impact_bps
        max_frac = float(self.config.max_impact_bps) / 10000.0
        if impact > max_frac:
            impact = max_frac

        if side.upper() == "BUY":
            return float(base_price * (1.0 + impact))
        else:
            return float(base_price * (1.0 - impact))
