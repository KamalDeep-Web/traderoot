"""RiskEngine: enforce position and exposure rules in live trading.

Provides a small, synchronous risk validator. In production this module
would include mark-to-market, stop-loss monitoring and more extensive
checks. For Phase-E we provide a straightforward implementation that
uses `PositionLimits` to validate orders.
"""

from __future__ import annotations

from typing import Any, Dict

from traderoot.risk.position_limits import PositionLimits


class RiskEngine:
    """Validate proposed orders against configured limits.

    Keeps a lightweight view of positions to evaluate per-symbol limits.
    """

    def __init__(self, limits: PositionLimits | None = None) -> None:
        self.limits = limits or PositionLimits()
        # positions: symbol -> signed size
        self.positions: Dict[str, float] = {}

    def validate(self, order: Dict[str, Any], portfolio_equity: float | None = None) -> bool:
        """Return True if `order` is allowed.

        Expected order fields: symbol, quantity (signed), side, price
        """
        symbol = order.get("symbol")
        qty = float(order.get("quantity", 0.0))

        current = float(self.positions.get(symbol, 0.0))
        # PositionLimits expects signed proposed_qty (positive buy, negative sell)
        proposed_signed = qty if (order.get("side", "BUY").upper() == "BUY") else -qty

        ok = self.limits.check_order(current_position=current, proposed_qty=proposed_signed, portfolio_equity=portfolio_equity)
        return bool(ok)

    def on_fill(self, symbol: str, signed_qty: float) -> None:
        """Update internal position view when a fill occurs.

        signed_qty: positive for buy, negative for sell
        """
        self.positions[symbol] = float(self.positions.get(symbol, 0.0) + signed_qty)
