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

    def register(self, event_bus: Any) -> None:
        """Subscribe to SignalEvent and publish OrderEvent or RiskRejectEvent."""
        from traderoot.events.events import SignalEvent, OrderEvent, RiskRejectEvent

        def _on_signal(event: SignalEvent) -> None:
            for o in getattr(event, "orders", []) or []:
                # build normalized order dict
                order = dict(o)
                # ensure fields: symbol, side, quantity, price
                if "symbol" not in order:
                    continue
                if "quantity" not in order:
                    order["quantity"] = float(order.get("qty", 1.0))
                # validate
                ok = self.validate(order, portfolio_equity=None)
                if ok:
                    try:
                        event_bus.publish(OrderEvent(order=order))
                    except Exception:
                        pass
                else:
                    try:
                        event_bus.publish(RiskRejectEvent(order=order, reason="limit_violation"))
                    except Exception:
                        pass

        event_bus.subscribe(SignalEvent, _on_signal)
